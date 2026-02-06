"""Excel/CSV Parser Service for Naukri Profile Exports."""
from typing import List, Dict, Any, Optional
from openpyxl import load_workbook
from io import BytesIO, StringIO
import csv


class ExcelParser:
    """Parse Naukri Excel/CSV export files."""
    
    # Core columns for resume matching (map Excel headers to internal keys)
    COLUMN_MAP = {
        "Name": "name",
        "Email ID": "email",
        "Phone Number": "phone",
        "Current Location": "location",
        "Total Experience": "experience",
        "Curr. Company name": "current_company",
        "Curr. Company Designation": "designation",
        "Department": "department",
        "Role": "role",
        "Industry": "industry",
        "Key Skills": "skills",
        "Annual Salary": "salary",
        "Notice period/ Availability to join": "notice_period",
        "Resume Headline": "headline",
        "Summary": "summary",
        "Under Graduation degree": "ug_degree",
        "UG Specialization": "ug_specialization",
        "UG University/institute Name": "ug_university",
        "UG Graduation year": "ug_year",
        "Post graduation degree": "pg_degree",
        "PG specialization": "pg_specialization",
        "PG university/institute name": "pg_university",
        "PG graduation year": "pg_year",
        "Doctorate degree": "phd_degree",
        "Doctorate specialization": "phd_specialization",
        "Candidate profile": "full_profile"
    }
    
    def parse_file(self, file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        Parse Excel or CSV file based on extension.
        
        Args:
            file_bytes: File content as bytes
            filename: Original filename to detect format
            
        Returns:
            List of parsed candidate profiles
        """
        if filename.lower().endswith('.csv'):
            return self.parse_csv(file_bytes)
        else:
            return self.parse_excel(file_bytes)
    
    def parse_csv(self, file_bytes: bytes) -> List[Dict[str, Any]]:
        """
        Parse Naukri CSV export file.
        
        Args:
            file_bytes: CSV file content as bytes
            
        Returns:
            List of parsed candidate profiles
        """
        # Decode bytes to string
        try:
            content = file_bytes.decode('utf-8')
        except UnicodeDecodeError:
            content = file_bytes.decode('latin-1')
        
        reader = csv.reader(StringIO(content))
        rows = list(reader)
        
        if not rows:
            return []
        
        headers = [str(h).strip() if h else "" for h in rows[0]]
        
        # Map header indices
        header_indices = {}
        for excel_header, internal_key in self.COLUMN_MAP.items():
            if excel_header in headers:
                header_indices[internal_key] = headers.index(excel_header)
        
        # Parse each row
        profiles = []
        for row_idx, row in enumerate(rows[1:], start=2):
            try:
                profile = self._parse_row(tuple(row), header_indices, row_idx)
                if profile:
                    profiles.append(profile)
            except Exception as e:
                print(f"⚠️ Error parsing row {row_idx}: {e}")
                continue
        
        return profiles
    
    def parse_excel(self, file_bytes: bytes) -> List[Dict[str, Any]]:
        """
        Parse Naukri Excel export file.
        
        Args:
            file_bytes: Excel file content as bytes
            
        Returns:
            List of parsed candidate profiles
        """
        wb = load_workbook(filename=BytesIO(file_bytes), read_only=True)
        ws = wb.active
        
        # Get headers from first row
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        
        headers = [str(h).strip() if h else "" for h in rows[0]]
        
        # Map header indices
        header_indices = {}
        for excel_header, internal_key in self.COLUMN_MAP.items():
            if excel_header in headers:
                header_indices[internal_key] = headers.index(excel_header)
        
        # Parse each row
        profiles = []
        for row_idx, row in enumerate(rows[1:], start=2):
            try:
                profile = self._parse_row(row, header_indices, row_idx)
                if profile:
                    profiles.append(profile)
            except Exception as e:
                print(f"⚠️ Error parsing row {row_idx}: {e}")
                continue
        
        wb.close()
        return profiles
    
    def _parse_row(
        self, 
        row: tuple, 
        header_indices: Dict[str, int],
        row_num: int
    ) -> Optional[Dict[str, Any]]:
        """Parse a single row into a candidate profile."""
        
        def get_value(key: str) -> Optional[str]:
            idx = header_indices.get(key)
            if idx is not None and idx < len(row) and row[idx]:
                return str(row[idx]).strip()
            return None
        
        name = get_value("name")
        if not name:
            return None  # Skip rows without name
        
        # Parse skills as list
        skills_str = get_value("skills") or ""
        skills = [s.strip() for s in skills_str.split(",") if s.strip()]
        
        # Parse experience
        exp_str = get_value("experience") or "0"
        try:
            # Handle formats like "3 Years" or "3.5"
            exp_years = float(exp_str.replace("Years", "").replace("Year", "").replace("years", "").strip())
        except:
            exp_years = 0.0
        
        # Build education string
        education_parts = []
        if get_value("phd_degree"):
            education_parts.append(f"PhD in {get_value('phd_specialization') or 'N/A'}")
        if get_value("pg_degree"):
            pg = get_value("pg_degree")
            pg_spec = get_value("pg_specialization")
            pg_uni = get_value("pg_university")
            education_parts.append(f"{pg} in {pg_spec or 'N/A'} from {pg_uni or 'N/A'}")
        if get_value("ug_degree"):
            ug = get_value("ug_degree")
            ug_spec = get_value("ug_specialization")
            ug_uni = get_value("ug_university")
            education_parts.append(f"{ug} in {ug_spec or 'N/A'} from {ug_uni or 'N/A'}")
        
        education = "; ".join(education_parts) if education_parts else None
        
        # Build raw text for embeddings (combine all meaningful fields)
        raw_text = self._build_searchable_text(
            name=name,
            headline=get_value("headline"),
            summary=get_value("summary"),
            skills=skills,
            experience=exp_years,
            current_company=get_value("current_company"),
            designation=get_value("designation"),
            role=get_value("role"),
            industry=get_value("industry"),
            education=education,
            full_profile=get_value("full_profile")
        )
        
        return {
            "name": name,
            "email": get_value("email"),
            "phone": get_value("phone"),
            "location": get_value("location"),
            "skills": skills,
            "experience_years": exp_years,
            "current_company": get_value("current_company"),
            "designation": get_value("designation"),
            "role": get_value("role"),
            "industry": get_value("industry"),
            "headline": get_value("headline"),
            "summary": get_value("summary"),
            "education": education,
            "notice_period": get_value("notice_period"),
            "salary": get_value("salary"),
            "raw_text": raw_text,
            "row_number": row_num
        }
    
    def _build_searchable_text(
        self,
        name: str,
        headline: Optional[str],
        summary: Optional[str],
        skills: List[str],
        experience: float,
        current_company: Optional[str],
        designation: Optional[str],
        role: Optional[str],
        industry: Optional[str],
        education: Optional[str],
        full_profile: Optional[str]
    ) -> str:
        """Build searchable text from profile fields."""
        
        # If full profile text is available, use it
        if full_profile and len(full_profile) > 100:
            return full_profile
        
        # Otherwise, construct from fields
        parts = []
        
        if headline:
            parts.append(f"Headline: {headline}")
        
        if summary:
            parts.append(f"Summary: {summary}")
        
        if designation and current_company:
            parts.append(f"Currently working as {designation} at {current_company}")
        elif designation:
            parts.append(f"Role: {designation}")
        
        if role:
            parts.append(f"Function: {role}")
        
        if industry:
            parts.append(f"Industry: {industry}")
        
        if experience > 0:
            parts.append(f"Experience: {experience} years")
        
        if skills:
            parts.append(f"Skills: {', '.join(skills)}")
        
        if education:
            parts.append(f"Education: {education}")
        
        return "\n".join(parts)


# Singleton instance
excel_parser = ExcelParser()
