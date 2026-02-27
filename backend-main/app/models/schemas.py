from pydantic import BaseModel

class ProductRequest(BaseModel):
    query: str