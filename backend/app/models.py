import uuid
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any
from sqlmodel import SQLModel, Field, Relationship, Column, JSON

class JobStatus(str, Enum):
    PENDIENTE = "PENDIENTE"
    APLICADO = "APLICADO"
    DESCARTADO = "DESCARTADO"
    ENTREVISTANDO = "ENTREVISTANDO"
    OFERTA = "OFERTA"

class JobSource(str, Enum):
    LINKEDIN = "LINKEDIN"
    WE_WORK_REMOTELY = "WE_WORK_REMOTELY"
    FLEXJOBS = "FLEXJOBS"
    REMOTE_OK = "REMOTE_OK"
    OTRO = "OTRO"

class User(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    email: str = Field(unique=True, index=True)
    name: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    cvs: List["BaseCV"] = Relationship(back_populates="user", sa_relationship_kwargs={"cascade": "all, delete-orphan"})

class BaseCV(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    name: str
    raw_text: str
    file_url: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    user: User = Relationship(back_populates="cvs")
    matches: List["JobMatch"] = Relationship(back_populates="base_cv", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    adapted_cvs: List["AdaptedCV"] = Relationship(back_populates="base_cv", sa_relationship_kwargs={"cascade": "all, delete-orphan"})

class JobOffer(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str
    company: str
    location: str
    url: str = Field(unique=True, index=True)
    description: str
    published_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    status: JobStatus = Field(default=JobStatus.PENDIENTE)
    source: JobSource = Field(default=JobSource.LINKEDIN)
    
    matches: List["JobMatch"] = Relationship(back_populates="job_offer", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    adapted_cvs: List["AdaptedCV"] = Relationship(back_populates="job_offer", sa_relationship_kwargs={"cascade": "all, delete-orphan"})

class JobMatch(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    job_offer_id: str = Field(foreign_key="joboffer.id")
    base_cv_id: str = Field(foreign_key="basecv.id")
    match_rate: float
    missing_keywords: List[str] = Field(default=[], sa_column=Column(JSON))
    strengths: List[str] = Field(default=[], sa_column=Column(JSON))
    weaknesses: List[str] = Field(default=[], sa_column=Column(JSON))
    analysis_details: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    job_offer: JobOffer = Relationship(back_populates="matches")
    base_cv: BaseCV = Relationship(back_populates="matches")

class AdaptedCV(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    job_offer_id: str = Field(foreign_key="joboffer.id")
    base_cv_id: str = Field(foreign_key="basecv.id")
    adapted_content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    job_offer: JobOffer = Relationship(back_populates="adapted_cvs")
    base_cv: BaseCV = Relationship(back_populates="adapted_cvs")
