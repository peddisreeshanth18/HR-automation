"""Export endpoints for downloading match results."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import csv
import io
from datetime import datetime
from typing import Optional

router = APIRouter(prefix="/api/export", tags=["export"])


@router.post("/csv")
async def export_to_csv(results: dict):
    """
    Export match results to CSV format.
    
    Expects the full MatchResponse object as input.
    """
    try:
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "Rank",
            "Candidate Name",
            "Final Score",
            "Vector Score",
            "LLM Score",
            "Skills Score",
            "Experience Score",
            "Matched Skills",
            "Missing Skills",
            "Reasoning"
        ])
        
        # Data rows
        for result in results.get("results", []):
            score = result.get("score", {})
            skill_matches = result.get("skill_matches", [])
            matched = [s["skill"] for s in skill_matches if s.get("matched")]
            missing = [s["skill"] for s in skill_matches if not s.get("matched")]
            
            writer.writerow([
                result.get("rank", "-"),
                result.get("candidate_name", "Unknown"),
                f"{score.get('final_score', 0):.1f}",
                f"{score.get('vector_score', 0):.1f}",
                f"{score.get('llm_score', 0):.1f}",
                f"{score.get('skills_score', 0):.1f}",
                f"{score.get('experience_score', 0):.1f}",
                ", ".join(matched[:10]),
                ", ".join(missing[:10]),
                result.get("reasoning", "")[:200]
            ])
        
        output.seek(0)
        
        filename = f"matchflow_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode('utf-8')),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


@router.post("/clipboard")
async def get_clipboard_text(results: dict):
    """
    Get formatted text for clipboard copy.
    
    Returns a formatted text summary of top candidates.
    """
    try:
        lines = []
        job_title = results.get("job_title", "Position")
        
        lines.append(f"# Match Results: {job_title}")
        lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"Total Candidates: {results.get('total_candidates', 0)}")
        lines.append("")
        lines.append("## Top Candidates")
        lines.append("")
        
        for result in results.get("results", [])[:10]:
            score = result.get("score", {})
            name = result.get("candidate_name", "Unknown")
            final = score.get("final_score", 0)
            rank = result.get("rank", "-")
            
            # Get matched skills
            skill_matches = result.get("skill_matches", [])
            matched = [s["skill"] for s in skill_matches if s.get("matched")]
            
            lines.append(f"**{rank}. {name}** - {final:.0f}%")
            lines.append(f"   Skills: {', '.join(matched[:5])}")
            lines.append("")
        
        return {"text": "\n".join(lines)}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Clipboard format failed: {str(e)}")


@router.post("/pdf")
async def export_to_pdf(results: dict):
    """
    Export top candidates to PDF with contact details.
    
    Generates a professional PDF report with:
    - Candidate name, rank, and score
    - Contact info (email, phone)
    - Skills and experience
    - AI analysis reasoning
    """
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, alignment=TA_CENTER, spaceAfter=20)
        heading_style = ParagraphStyle('Heading', parent=styles['Heading2'], fontSize=14, spaceAfter=10, textColor=colors.HexColor('#10b981'))
        normal_style = ParagraphStyle('Normal', parent=styles['Normal'], fontSize=10, spaceAfter=5)
        small_style = ParagraphStyle('Small', parent=styles['Normal'], fontSize=9, textColor=colors.gray)
        
        elements = []
        
        # Title
        job_title = results.get("job_title", "Position")
        elements.append(Paragraph(f"Top Candidates Report", title_style))
        elements.append(Paragraph(f"Job: {job_title}", normal_style))
        elements.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", small_style))
        elements.append(Spacer(1, 20))
        
        # Top candidates
        candidates = results.get("results", [])[:5]
        
        for i, candidate in enumerate(candidates):
            # Get candidate details
            name = candidate.get("candidate_name") or candidate.get("name", "Unknown")
            rank = candidate.get("rank", i + 1)
            
            # Score handling - check direct final_score first, then score dict
            final_score = candidate.get("final_score")
            if final_score is None:
                score_data = candidate.get("score", {})
                if isinstance(score_data, dict):
                    final_score = score_data.get("final_score", 0)
                else:
                    final_score = 0
            
            email = candidate.get("email", "N/A")
            phone = candidate.get("phone", "N/A")
            location = candidate.get("location", "N/A")
            experience = candidate.get("experience_years", "N/A")
            
            # Skills
            skill_matches = candidate.get("skill_matches", [])
            if skill_matches:
                matched_skills = [s["skill"] for s in skill_matches if s.get("matched")]
            else:
                matched_skills = candidate.get("matched_skills", [])
            
            reasoning = candidate.get("reasoning", "")
            
            # Candidate header
            score_color = '#10b981' if final_score >= 70 else '#f59e0b' if final_score >= 50 else '#6b7280'
            elements.append(Paragraph(
                f"<b>#{rank}. {name}</b> - <font color='{score_color}'>{final_score:.0f}%</font>", 
                heading_style
            ))
            
            # Contact table
            contact_data = [
                ["Email:", str(email) if email else "N/A"],
                ["Phone:", str(phone) if phone else "N/A"],
                ["Location:", str(location) if location else "N/A"],
                ["Experience:", f"{experience} years" if experience else "N/A"],
            ]
            
            contact_table = Table(contact_data, colWidths=[1.2*inch, 4*inch])
            contact_table.setStyle(TableStyle([
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('TEXTCOLOR', (0, 0), (0, -1), colors.gray),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ]))
            elements.append(contact_table)
            
            # Skills
            if matched_skills:
                skills_text = ", ".join(matched_skills[:8])
                elements.append(Paragraph(f"<b>Skills:</b> {skills_text}", normal_style))
            
            # AI Reasoning
            if reasoning:
                reasoning_short = reasoning[:300] + "..." if len(reasoning) > 300 else reasoning
                elements.append(Paragraph(f"<b>AI Analysis:</b> {reasoning_short}", small_style))
            
            elements.append(Spacer(1, 15))
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        
        filename = f"top_candidates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        
        return StreamingResponse(
            buffer,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF export failed: {str(e)}")

