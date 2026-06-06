from datetime import datetime
from pydantic import BaseModel
from typing import List, Optional
from app.models import JobStatus, JobSource

class JobOfferBase(BaseModel):
    title: str
    company: str
    location: str
    url: str
    description: str
    published_at: Optional[datetime] = None
    status: JobStatus = JobStatus.PENDIENTE
    source: JobSource = JobSource.LINKEDIN

class JobOfferCreate(JobOfferBase):
    pass

class JobOfferResponse(JobOfferBase):
    id: str
    created_at: datetime

    class Config:
        from_attributes = True

class TextCVCreate(BaseModel):
    name: str
    text: str

class BaseCVResponse(BaseModel):
    id: str
    name: str
    raw_text: str
    file_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class ScrapingRequest(BaseModel):
    position: str = "Senior Full Stack Developer"
    location: str = "Worldwide"
    time_range: str = "r604800"

class JobMatchResponse(BaseModel):
    id: str
    job_offer_id: str
    base_cv_id: str
    match_rate: float
    missing_keywords: List[str]
    strengths: List[str]
    weaknesses: List[str]
    analysis_details: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- ESTRUCTURAS PARA EL CREADOR DE CV INTELIGENTE ---
class WorkExperience(BaseModel):
    company: str
    position: str
    period: str
    highlights: List[str]

class EducationItem(BaseModel):
    institution: str
    degree: str
    period: str

class AdaptedCVStructure(BaseModel):
    name: str
    email: str
    phone: str
    location: str
    profileSummary: str
    skillsFrontend: List[str]
    skillsBackend: List[str]
    skillsOther: List[str]
    experience: List[WorkExperience]
    education: List[EducationItem]

class AdaptedCVResponse(BaseModel):
    id: str
    job_offer_id: str
    base_cv_id: str
    adapted_content: str  # Puede contener el string JSON original
    created_at: datetime

    class Config:
        from_attributes = True

class MatchAnalysisResult(BaseModel):
    matchRate: float
    strengths: List[str]
    missingKeywords: List[str]
    weaknesses: List[str]
    recommendations: str
