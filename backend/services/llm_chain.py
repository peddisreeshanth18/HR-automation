"""LLM Service using Groq API (fast, reliable, free tier)."""
import json
import re
import httpx
from typing import Dict, Any, Optional
from config import settings
from models.prompts import (
    SKILL_EXTRACTION_PROMPT,
    RESUME_JD_MATCH_PROMPT,
    RESUME_PARSING_PROMPT
)


class LLMChain:
    """LLM service using Groq API via HTTP requests."""
    
    GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
    
    def __init__(self):
        self._client = None
    
    @property
    def client(self) -> httpx.Client:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.Client(timeout=60.0)
        return self._client
    
    def _call_llm(self, prompt: str) -> str:
        """Make API call to Groq."""
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        
        # Truncate prompt if too long (max ~8000 chars for most models)
        if len(prompt) > 8000:
            prompt = prompt[:8000] + "\n\n[Content truncated]"
        
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": settings.TEMPERATURE,
            "max_tokens": settings.MAX_TOKENS
        }
        
        try:
            response = self.client.post(
                self.GROQ_URL,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                error_detail = response.text
                print(f"⚠️ Groq API Error {response.status_code}: {error_detail}")
                raise Exception(f"Groq API error: {error_detail}")
            
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            print(f"⚠️ HTTP Error: {e}")
            raise
        except Exception as e:
            print(f"⚠️ LLM call failed: {e}")
            raise
    
    def _extract_json(self, text: str) -> Dict:
        """Extract JSON from LLM response text."""
        # Try to find JSON in the response
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        return {}
    
    def _format_prompt(self, template: str, **kwargs) -> str:
        """Format prompt template with variables."""
        result = template
        for key, value in kwargs.items():
            result = result.replace(f"{{{key}}}", str(value))
        return result
    
    def extract_skills(self, resume_text: str) -> Dict[str, Any]:
        """
        Extract skills from resume text.
        
        Returns:
            Dict with technical_skills, soft_skills, tools, certifications
        """
        prompt = self._format_prompt(SKILL_EXTRACTION_PROMPT, resume_text=resume_text)
        
        try:
            response = self._call_llm(prompt)
            return self._extract_json(response)
        except Exception as e:
            print(f"Skill extraction error: {e}")
            return {
                "technical_skills": [],
                "soft_skills": [],
                "tools": [],
                "certifications": []
            }
    
    def parse_resume(self, resume_text: str) -> Dict[str, Any]:
        """
        Parse resume to extract structured information.
        
        Returns:
            Dict with name, email, phone, experience_years, education, skills
        """
        prompt = self._format_prompt(RESUME_PARSING_PROMPT, resume_text=resume_text)
        
        try:
            response = self._call_llm(prompt)
            return self._extract_json(response)
        except Exception as e:
            print(f"Resume parsing error: {e}")
            return {
                "name": "Unknown",
                "email": None,
                "phone": None,
                "experience_years": None,
                "education": None,
                "skills": [],
                "summary": ""
            }
    
    def analyze_match(
        self,
        resume_text: str,
        job_title: str,
        job_description: str,
        required_skills: list,
        preferred_skills: list,
        min_experience: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Analyze resume-JD match using LLM.
        
        Returns:
            Dict with scores (skills, experience, education, project),
            matched_skills, missing_skills, reasoning
        """
        prompt = self._format_prompt(
            RESUME_JD_MATCH_PROMPT,
            resume_text=resume_text,
            job_title=job_title,
            job_description=job_description,
            required_skills=", ".join(required_skills) if required_skills else "Not specified",
            preferred_skills=", ".join(preferred_skills) if preferred_skills else "Not specified",
            min_experience=min_experience if min_experience else "Not specified"
        )
        
        try:
            response = self._call_llm(prompt)
            result = self._extract_json(response)
            
            # Ensure all required fields exist with defaults
            return {
                "skills_score": result.get("skills_score", 0),
                "experience_score": result.get("experience_score", 0),
                "education_score": result.get("education_score", 0),
                "project_score": result.get("project_score", 0),
                "total_score": result.get("total_score", 0),
                "matched_skills": result.get("matched_skills", []),
                "missing_skills": result.get("missing_skills", []),
                "reasoning": result.get("reasoning", "Unable to analyze match.")
            }
            
        except Exception as e:
            print(f"Match analysis error: {e}")
            return {
                "skills_score": 0,
                "experience_score": 0,
                "education_score": 0,
                "project_score": 0,
                "total_score": 0,
                "matched_skills": [],
                "missing_skills": required_skills,
                "reasoning": f"Analysis failed: {str(e)}"
            }


# Singleton instance
llm_chain = LLMChain()
