from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=128)


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class FileUploadResponse(BaseModel):
    upload_index: int
    filename: str
    original_filename: str
    user_folder: str


class UserFile(BaseModel):
    upload_index: int
    filename: str
    size_bytes: int


class UserFileListResponse(BaseModel):
    user_folder: str
    files: list[UserFile]


class UserFileDbRecord(BaseModel):
    upload_index: int
    filename: str
    original_filename: str
    created_at: str


class UserFileDbListResponse(BaseModel):
    user_folder: str
    files: list[UserFileDbRecord]


class FileRenameRequest(BaseModel):
    new_filename: str = Field(min_length=1, max_length=255)


class FileRenameResponse(BaseModel):
    old_filename: str
    new_filename: str
    original_filename: str


class FileDeleteResponse(BaseModel):
    filename: str
    deleted: bool = True
