import shutil
from contextlib import asynccontextmanager
from pathlib import Path

import jwt
from fastapi import Cookie, Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.db import get_connection, init_db
from app.schemas import (
    FileDeleteResponse,
    FileRenameRequest,
    FileRenameResponse,
    FileUploadResponse,
    TokenResponse,
    UserCreate,
    UserFileDbListResponse,
    UserFileDbRecord,
    UserFile,
    UserFileListResponse,
    UserLogin,
    UserOut,
)
from app.security import ALGORITHM, SECRET_KEY, create_access_token, hash_password, verify_password


BASE_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = BASE_DIR / "uploads"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
ALLOWED_EXCEL_EXTENSIONS = {".xlsx", ".xls", ".xlsm"}
SESSION_COOKIE_NAME = "session_token"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    UPLOADS_DIR.mkdir(exist_ok=True)
    yield


app = FastAPI(title="FastAPI Auth App", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def sanitize_folder_name(value: str) -> str:
    sanitized = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return sanitized.strip("_") or "user"


def get_user_record(username: str):
    with get_connection() as connection:
        db_user = connection.execute(
            "SELECT id, username FROM users WHERE username = ?",
            (username,),
        ).fetchone()

    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return db_user


def get_user_dir(username: str) -> tuple[dict, Path, str]:
    db_user = get_user_record(username)
    folder_name = f'{db_user["id"]}_{sanitize_folder_name(db_user["username"])}'
    user_dir = UPLOADS_DIR / folder_name
    user_dir.mkdir(parents=True, exist_ok=True)
    return db_user, user_dir, folder_name


def get_user_file_record(user_id: int, filename: str):
    with get_connection() as connection:
        file_record = connection.execute(
            """
            SELECT upload_index, stored_filename, original_filename
            FROM user_files
            WHERE user_id = ? AND stored_filename = ?
            """,
            (user_id, filename),
        ).fetchone()

    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    return file_record


def validate_excel_filename(filename: str) -> str:
    safe_filename = Path(filename).name
    if safe_filename != filename or safe_filename in {"", ".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )

    if Path(safe_filename).suffix.lower() not in ALLOWED_EXCEL_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Excel files (.xlsx, .xls, .xlsm) are allowed",
        )

    return safe_filename


def get_user_file_path(username: str, filename: str):
    db_user, user_dir, folder_name = get_user_dir(username)
    safe_filename = validate_excel_filename(filename)

    file_record = get_user_file_record(db_user["id"], safe_filename)
    file_path = user_dir / file_record["stored_filename"]

    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found on disk",
        )

    if file_path.suffix.lower() not in ALLOWED_EXCEL_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is not a supported Excel document",
        )

    return file_path, folder_name, file_record


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=60 * 30,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
    )


def get_username_from_session_token(session_token: str | None) -> str | None:
    if not session_token:
        return None

    try:
        payload = jwt.decode(session_token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None

    username = payload.get("sub")
    return username if isinstance(username, str) and username else None


def get_current_user(session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME)) -> str:
    username = get_username_from_session_token(session_token)
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return username


def create_file_record_with_reserved_index(
    user_id: int,
    original_filename: str,
    extension: str,
) -> tuple[int, str]:
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT COALESCE(MAX(upload_index), 0) AS max_upload_index
            FROM user_files
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        upload_index = int(row["max_upload_index"]) + 1
        stored_filename = f"{upload_index}{extension}"
        connection.execute(
            """
            INSERT INTO user_files (user_id, upload_index, stored_filename, original_filename)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, upload_index, stored_filename, original_filename),
        )
        connection.commit()
    return upload_index, stored_filename


@app.get("/")
def read_root(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
    )


@app.get("/register-page")
def register_page(request: Request):
    username = get_username_from_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if username:
        return RedirectResponse(url="/files-page", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="register.html",
    )


@app.get("/login-page")
def login_page(request: Request):
    username = get_username_from_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if username:
        return RedirectResponse(url="/files-page", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
    )


@app.get("/files-page")
def files_page(request: Request):
    username = get_username_from_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if not username:
        return RedirectResponse(url="/login-page", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="files.html",
    )


@app.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(user: UserCreate):
    with get_connection() as connection:
        existing_user = connection.execute(
            "SELECT id FROM users WHERE username = ?",
            (user.username,),
        ).fetchone()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists",
            )

        cursor = connection.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (user.username, hash_password(user.password)),
        )
        connection.commit()

    return UserOut(id=cursor.lastrowid, username=user.username)


@app.post("/login", response_model=TokenResponse)
def login_user(user: UserLogin, response: Response):
    with get_connection() as connection:
        db_user = connection.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (user.username,),
        ).fetchone()

    if not db_user or not verify_password(user.password, db_user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    access_token = create_access_token(db_user["username"])
    set_session_cookie(response, access_token)
    return TokenResponse(message="Login successful")


@app.post("/logout", response_model=TokenResponse)
def logout_user(response: Response):
    clear_session_cookie(response)
    return TokenResponse(message="Logout successful")


@app.get("/me", response_model=UserOut)
def read_current_user(username: str = Depends(get_current_user)):
    db_user = get_user_record(username)
    return UserOut(id=db_user["id"], username=db_user["username"])


@app.post("/upload-excel", response_model=FileUploadResponse)
def upload_excel_file(
    file: UploadFile = File(...),
    username: str = Depends(get_current_user),
):
    original_filename = validate_excel_filename(file.filename or "")
    extension = Path(original_filename).suffix.lower()

    db_user, user_dir, folder_name = get_user_dir(username)

    upload_index, saved_filename = create_file_record_with_reserved_index(
        db_user["id"],
        original_filename,
        extension,
    )
    destination = user_dir / saved_filename

    try:
        with destination.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception:
        with get_connection() as connection:
            connection.execute(
                """
                DELETE FROM user_files
                WHERE user_id = ? AND upload_index = ?
                """,
                (db_user["id"], upload_index),
            )
            connection.commit()
        if destination.exists():
            destination.unlink()
        raise

    return FileUploadResponse(
        upload_index=upload_index,
        filename=saved_filename,
        original_filename=original_filename,
        user_folder=folder_name,
    )


@app.get("/my-files", response_model=UserFileListResponse)
def list_user_files(username: str = Depends(get_current_user)):
    db_user, user_dir, folder_name = get_user_dir(username)
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT upload_index, stored_filename
            FROM user_files
            WHERE user_id = ?
            ORDER BY upload_index
            """,
            (db_user["id"],),
        ).fetchall()

    files = []
    for row in rows:
        file_path = user_dir / row["stored_filename"]
        if file_path.is_file() and file_path.suffix.lower() in ALLOWED_EXCEL_EXTENSIONS:
            files.append(
                UserFile(
                    upload_index=row["upload_index"],
                    filename=file_path.name,
                    size_bytes=file_path.stat().st_size,
                )
            )
    return UserFileListResponse(user_folder=folder_name, files=files)


@app.get("/my-files-db", response_model=UserFileDbListResponse)
def list_user_files_from_db(username: str = Depends(get_current_user)):
    db_user, _, folder_name = get_user_dir(username)
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT upload_index, stored_filename, original_filename, created_at
            FROM user_files
            WHERE user_id = ?
            ORDER BY upload_index
            """,
            (db_user["id"],),
        ).fetchall()

    files = [
        UserFileDbRecord(
            upload_index=row["upload_index"],
            filename=row["stored_filename"],
            original_filename=row["original_filename"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
    return UserFileDbListResponse(user_folder=folder_name, files=files)


@app.put("/rename-excel/{filename}", response_model=FileRenameResponse)
def rename_excel_file(
    filename: str,
    payload: FileRenameRequest,
    username: str = Depends(get_current_user),
):
    db_user, user_dir, _ = get_user_dir(username)
    file_path, _, file_record = get_user_file_path(username, filename)
    new_filename = validate_excel_filename(payload.new_filename)

    if new_filename == file_record["stored_filename"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New filename must be different from the current filename",
        )

    target_path = user_dir / new_filename
    if target_path.exists():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A file with this name already exists",
        )

    file_path.rename(target_path)
    try:
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE user_files
                SET stored_filename = ?
                WHERE user_id = ? AND stored_filename = ?
                """,
                (new_filename, db_user["id"], file_record["stored_filename"]),
            )
            connection.commit()
    except Exception:
        if target_path.exists():
            target_path.rename(file_path)
        raise

    return FileRenameResponse(
        old_filename=file_record["stored_filename"],
        new_filename=new_filename,
        original_filename=file_record["original_filename"],
    )


@app.get("/download-excel/{filename}")
def download_excel_file(
    filename: str,
    username: str = Depends(get_current_user),
):
    file_path, _, _ = get_user_file_path(username, filename)
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/vnd.ms-excel",
    )


@app.delete("/delete-excel/{filename}", response_model=FileDeleteResponse)
def delete_excel_file(
    filename: str,
    username: str = Depends(get_current_user),
):
    db_user = get_user_record(username)
    file_path, _, file_record = get_user_file_path(username, filename)
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            """
            DELETE FROM user_files
            WHERE user_id = ? AND stored_filename = ?
            """,
            (db_user["id"], file_record["stored_filename"]),
        )
        try:
            file_path.unlink()
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    return FileDeleteResponse(filename=file_path.name)
