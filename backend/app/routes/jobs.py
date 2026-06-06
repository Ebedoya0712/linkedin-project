import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select
from typing import List, Optional
from datetime import datetime, timedelta
from app.database import get_session, engine
from app.models import JobOffer, JobStatus
from app.schemas import JobOfferResponse, ScrapingRequest
from app.scraper import scrape_all_jobs

router = APIRouter(prefix="/jobs", tags=["Jobs"])

@router.get("/scrape/stream")
def scrape_stream(
    position: str = "Desarrollador Fullstack",
    location: str = "España",
    time_range: str = "r259200",
    technology: str = "",
    modality: str = "Cualquiera",
    sources: str = "linkedin,indeed,remoteok"
):
    def event_generator():
        # Open session inside the generator thread
        with Session(engine) as db:
            for event in scrape_all_jobs(position, location, time_range, technology, modality, sources):
                # If we found a job, save it to the DB!
                if event['type'] == 'job-found':
                    job_data = event['job']
                    # Check if exists
                    stmt = select(JobOffer).where(JobOffer.url == job_data['url'])
                    existing = db.exec(stmt).first()
                    if not existing:
                        db_job = JobOffer(
                            title=job_data['title'],
                            company=job_data['company'],
                            location=job_data['location'],
                            url=job_data['url'],
                            description=job_data['description'],
                            published_at=job_data['published_at'],
                            source=job_data['source']
                        )
                        db.add(db_job)
                        db.commit()
                        db.refresh(db_job)
                        event['job']['id'] = db_job.id
                    else:
                        event['job']['id'] = existing.id
                
                # Yield the event as SSE data
                yield f"data: {json.dumps(event, default=str)}\n\n"
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@router.get("/", response_model=List[JobOfferResponse])
def get_jobs(
    db: Session = Depends(get_session),
    q: Optional[str] = None,
    location: Optional[str] = None,
    status: Optional[JobStatus] = None,
    days: Optional[int] = Query(None, description="Filtrar ofertas de los últimos X días")
):
    stmt = select(JobOffer)
    
    # Filtros
    if q:
        stmt = stmt.where(JobOffer.title.ilike(f"%{q}%") | JobOffer.company.ilike(f"%{q}%"))
    if location:
        stmt = stmt.where(JobOffer.location.ilike(f"%{location}%"))
    if status:
        stmt = stmt.where(JobOffer.status == status)
    if days:
        date_limit = datetime.utcnow() - timedelta(days=days)
        stmt = stmt.where(JobOffer.published_at >= date_limit)
        
    stmt = stmt.order_by(JobOffer.published_at.desc())
    return db.exec(stmt).all()

@router.patch("/{job_id}/status", response_model=JobOfferResponse)
def update_job_status(job_id: str, status: JobStatus, db: Session = Depends(get_session)):
    job = db.get(JobOffer, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Oferta de empleo no encontrada")
    job.status = status
    db.add(job)
    db.commit()
    db.refresh(job)
    return job

@router.delete("/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_session)):
    job = db.get(JobOffer, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Oferta de empleo no encontrada")
    db.delete(job)
    db.commit()
    return {"message": "Oferta eliminada correctamente"}

@router.delete("/clear/pending")
def clear_pending_jobs(db: Session = Depends(get_session)):
    stmt = select(JobOffer).where(JobOffer.status == JobStatus.PENDIENTE)
    pending_jobs = db.exec(stmt).all()
    count = len(pending_jobs)
    for job in pending_jobs:
        db.delete(job)
    db.commit()
    return {"message": f"{count} ofertas pendientes eliminadas"}
