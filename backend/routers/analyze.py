"""Automated analysis endpoint - one-click Excel + JD matching."""
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import List, Optional
import uuid
import time
from datetime import datetime

from services.excel_parser import excel_parser
from services.embeddings import embedding_service
from services.vector_store import vector_store
from services.scorer import scorer
from models.schemas import MatchResult, MatchScore, SkillMatch

router = APIRouter(prefix="/api/analyze", tags=["Analyze"])


class AnalyzeResponse:
    """Response model for analysis."""
    pass


@router.post("/profiles")
async def analyze_profiles(
    excel_file: UploadFile = File(..., description="Naukri Excel/CSV export file (.xlsx, .xls, .csv)"),
    job_title: str = Form(..., description="Job title"),
    job_description: str = Form(..., description="Full job description"),
    required_skills: str = Form("", description="Comma-separated required skills"),
    preferred_skills: str = Form("", description="Comma-separated preferred skills"),
    min_experience: Optional[float] = Form(None, description="Minimum years of experience"),
    top_k: int = Form(10, description="Number of top candidates to return")
):
    """
    🚀 One-click profile analysis!
    
    Upload your Naukri Excel/CSV file + provide job description = Get ranked candidates instantly.
    
    **Steps performed automatically:**
    1. Parse all profiles from Excel/CSV
    2. Generate embeddings for each profile
    3. Create job description
    4. Match all profiles against JD
    5. Return ranked candidates with scores
    
    **Returns:**
    - Ranked list of candidates (best match first)
    - Match scores (vector similarity + LLM analysis)
    - Skill match breakdown
    - AI reasoning for each candidate
    """
    start_time = time.time()
    
    # Validate file type
    filename = excel_file.filename.lower()
    if not filename.endswith(('.xlsx', '.xls', '.csv')):
        raise HTTPException(
            status_code=400, 
            detail="Only Excel (.xlsx, .xls) and CSV (.csv) files are supported"
        )
    
    try:
        # ========== STEP 1: Parse Excel/CSV ==========
        file_bytes = await excel_file.read()
        profiles = excel_parser.parse_file(file_bytes, excel_file.filename)
        
        if not profiles:
            raise HTTPException(
                status_code=400, 
                detail="No valid profiles found in file"
            )
        
        # ========== STEP 2: Import profiles to vector store ==========
        imported_count = 0
        imported_ids = []
        
        for profile in profiles:
            raw_text = profile.get("raw_text", "")
            if not raw_text or len(raw_text) < 20:
                continue
            
            embedding = embedding_service.embed_text(raw_text)
            resume_id = str(uuid.uuid4())
            
            metadata = {
                "name": profile.get("name", "Unknown"),
                "email": profile.get("email"),
                "phone": profile.get("phone"),
                "skills": profile.get("skills", []),
                "experience_years": profile.get("experience_years"),
                "education": profile.get("education"),
                "current_company": profile.get("current_company"),
                "designation": profile.get("designation"),
                "location": profile.get("location"),
                "raw_text": raw_text,
                "source": "naukri_excel",
                "created_at": datetime.now().isoformat()
            }
            
            vector_store.add_resume(
                resume_id=resume_id,
                embedding=embedding,
                metadata=metadata
            )
            imported_ids.append(resume_id)
            imported_count += 1
        
        if imported_count == 0:
            raise HTTPException(
                status_code=400, 
                detail="No profiles could be imported - check if profiles have sufficient data"
            )
        
        # ========== STEP 3: Create Job Description ==========
        job_id = str(uuid.uuid4())
        
        # Parse skills from comma-separated string
        req_skills = [s.strip() for s in required_skills.split(",") if s.strip()]
        pref_skills = [s.strip() for s in preferred_skills.split(",") if s.strip()]
        
        combined_text = f"{job_title}\n\n{job_description}\n\nRequired Skills: {', '.join(req_skills)}"
        job_embedding = embedding_service.embed_text(combined_text)
        
        job_metadata = {
            "title": job_title,
            "description": job_description,
            "required_skills": req_skills,
            "preferred_skills": pref_skills,
            "min_experience_years": min_experience,
            "created_at": datetime.now().isoformat()
        }
        
        vector_store.add_job(
            job_id=job_id,
            embedding=job_embedding,
            metadata=job_metadata
        )
        
        # ========== STEP 4: Run Matching ==========
        results = scorer.rank_candidates(job_id=job_id, top_k=top_k)
        
        processing_time = (time.time() - start_time) * 1000
        
        # ========== STEP 5: Build Response with contact details ==========
        enriched_results = []
        for r in results:
            # Get full metadata from vector store
            resume_data = vector_store.get_resume(r.resume_id)
            metadata = resume_data.get("metadata", {}) if resume_data else {}
            
            enriched_results.append({
                "rank": r.rank,
                "name": r.candidate_name,
                "resume_id": r.resume_id,
                # Contact details from Excel/CSV
                "email": metadata.get("email"),
                "phone": metadata.get("phone"),
                "location": metadata.get("location"),
                "experience_years": metadata.get("experience_years"),
                "current_company": metadata.get("current_company"),
                "designation": metadata.get("designation"),
                # Scores
                "final_score": r.score.final_score,
                "vector_score": r.score.vector_score,
                "llm_score": r.score.llm_score,
                "skills_score": r.score.skills_score,
                "experience_score": r.score.experience_score,
                "education_score": r.score.education_score,
                "matched_skills": [sm.skill for sm in r.skill_matches if sm.matched],
                "missing_skills": [sm.skill for sm in r.skill_matches if not sm.matched],
                "reasoning": r.reasoning
            })
        
        return {
            "status": "success",
            "job_id": job_id,
            "job_title": job_title,
            "profiles_parsed": len(profiles),
            "profiles_imported": imported_count,
            "candidates_ranked": len(results),
            "processing_time_ms": round(processing_time, 2),
            "results": enriched_results
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Error analyzing profiles: {str(e)}"
        )
