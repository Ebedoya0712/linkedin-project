from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from app.database import get_session
from app.models import JobOffer, BaseCV, JobMatch, AdaptedCV
from app.schemas import JobMatchResponse, AdaptedCVResponse
from app.ai_service import calculate_match_rate, generate_adapted_cv

router = APIRouter(prefix="/analysis", tags=["Analysis"])

@router.post("/match", response_model=JobMatchResponse)
def run_match_analysis(
    job_offer_id: str,
    base_cv_id: str,
    db: Session = Depends(get_session)
):
    # 1. Buscar si ya existe la oferta y el CV
    job = db.get(JobOffer, job_offer_id)
    if not job:
        raise HTTPException(status_code=404, detail="Oferta de empleo no encontrada")
        
    cv = db.get(BaseCV, base_cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="Currículum base no encontrado")
        
    # 2. Verificar si ya existe un análisis previo
    stmt = select(JobMatch).where(JobMatch.job_offer_id == job_offer_id, JobMatch.base_cv_id == base_cv_id)
    existing_match = db.exec(stmt).first()
    
    # 3. Invocar al servicio de IA
    try:
        analysis = calculate_match_rate(cv.raw_text, job.description)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en el servicio de IA: {str(e)}")
        
    # 4. Guardar o actualizar en base de datos
    if existing_match:
        existing_match.match_rate = analysis["matchRate"]
        existing_match.strengths = analysis["strengths"]
        existing_match.missing_keywords = analysis["missingKeywords"]
        existing_match.weaknesses = analysis["weaknesses"]
        existing_match.analysis_details = analysis["recommendations"]
        db.add(existing_match)
        db.commit()
        db.refresh(existing_match)
        return existing_match
    else:
        new_match = JobMatch(
            job_offer_id=job_offer_id,
            base_cv_id=base_cv_id,
            match_rate=analysis["matchRate"],
            strengths=analysis["strengths"],
            missing_keywords=analysis["missingKeywords"],
            weaknesses=analysis["weaknesses"],
            analysis_details=analysis["recommendations"]
        )
        db.add(new_match)
        db.commit()
        db.refresh(new_match)
        return new_match

@router.post("/adapt", response_model=AdaptedCVResponse)
def adapt_cv(
    job_offer_id: str,
    base_cv_id: str,
    db: Session = Depends(get_session)
):
    # 1. Buscar si ya existe la oferta y el CV
    job = db.get(JobOffer, job_offer_id)
    if not job:
        raise HTTPException(status_code=404, detail="Oferta de empleo no encontrada")
        
    cv = db.get(BaseCV, base_cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="Currículum base no encontrado")
        
    # 2. Intentar buscar palabras clave faltantes si existe análisis previo
    stmt_match = select(JobMatch).where(JobMatch.job_offer_id == job_offer_id, JobMatch.base_cv_id == base_cv_id)
    match_record = db.exec(stmt_match).first()
    missing_keywords = match_record.missing_keywords if match_record else []
    
    # 3. Invocar al servicio de IA para adaptar el CV
    try:
        adapted_content = generate_adapted_cv(cv.raw_text, job.description, missing_keywords)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en el servicio de IA: {str(e)}")
        
    # 4. Guardar o actualizar en base de datos
    stmt_cv = select(AdaptedCV).where(AdaptedCV.job_offer_id == job_offer_id, AdaptedCV.base_cv_id == base_cv_id)
    existing_adapted = db.exec(stmt_cv).first()
    
    if existing_adapted:
        existing_adapted.adapted_content = adapted_content
        db.add(existing_adapted)
        db.commit()
        db.refresh(existing_adapted)
        return existing_adapted
    else:
        new_adapted = AdaptedCV(
            job_offer_id=job_offer_id,
            base_cv_id=base_cv_id,
            adapted_content=adapted_content
        )
        db.add(new_adapted)
        db.commit()
        db.refresh(new_adapted)
        return new_adapted

@router.get("/match/{job_offer_id}/{base_cv_id}", response_model=JobMatchResponse)
def get_match_analysis(job_offer_id: str, base_cv_id: str, db: Session = Depends(get_session)):
    stmt = select(JobMatch).where(JobMatch.job_offer_id == job_offer_id, JobMatch.base_cv_id == base_cv_id)
    record = db.exec(stmt).first()
    if not record:
        raise HTTPException(status_code=404, detail="No existe un análisis de match previo para esta combinación.")
    return record

@router.get("/adapt/{job_offer_id}/{base_cv_id}", response_model=AdaptedCVResponse)
def get_adapted_cv(job_offer_id: str, base_cv_id: str, db: Session = Depends(get_session)):
    stmt = select(AdaptedCV).where(AdaptedCV.job_offer_id == job_offer_id, AdaptedCV.base_cv_id == base_cv_id)
    record = db.exec(stmt).first()
    if not record:
        raise HTTPException(status_code=404, detail="No se ha generado un currículum adaptado para esta combinación.")
    return record
