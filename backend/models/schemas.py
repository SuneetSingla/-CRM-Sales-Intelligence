"""Request/response shapes. Pydantic validates input at the boundary."""
from pydantic import BaseModel
from typing import Optional


class LoginResp(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class CustomerIn(BaseModel):
    name: str
    industry: str
    region_id: Optional[int] = None
    owner_id: Optional[int] = None


class LeadIn(BaseModel):
    customer_id: int
    source_id: int
    owner_id: Optional[int] = None
    status: str = "new"


class OpportunityIn(BaseModel):
    customer_id: int
    owner_id: Optional[int] = None
    lead_id: Optional[int] = None
    amount: float
    stage: str = "qualified"


class ActivityIn(BaseModel):
    customer_id: Optional[int] = None
    opportunity_id: Optional[int] = None
    type: str
