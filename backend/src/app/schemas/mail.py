from pydantic import BaseModel, HttpUrl, NameEmail


class ShareRequest(BaseModel):
    document_url: HttpUrl
    email: NameEmail
