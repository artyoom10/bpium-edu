from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9_]{3,40}$")
    password: SecretStr = Field(min_length=10, max_length=128)


class Session(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 1800
