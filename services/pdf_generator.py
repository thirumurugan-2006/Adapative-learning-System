import os
from typing import List, Dict, Any
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, KeepTogether
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.lib import colors

from config import UPLOAD_FOLDER

def generate_student_report_pdf(
    student_name: str,
    assessment_date: str,
    filename: str,
    overall_score: float,
    accuracy_percentage: float,
    total_questions: int,
    correct_answers: int,
    incorrect_answers: int,
    partial_answers: int,
    strong_concepts: List[str],
    weak_concepts: List[str],
    weak_topics_details: List[Dict[str, Any]],
    study_recommendations: Dict[str, Any],
    final_motivation_message: str,
    pdf_filename: str = "personalized_student_report.pdf"
) -> str:
    """
    Generate a professional multi-page PDF performance report for the student.
    Saves to the uploads folder and returns the absolute file path.
    """
    output_path = os.path.join(UPLOAD_FOLDER, pdf_filename)
    
    # Page setup
    doc = SimpleDocTemplate(
        output_path, 
        pagesize=letter,
        rightMargin=54,
        leftMargin=54,
        topMargin=54,
        bottomMargin=54
    )
    
    styles = getSampleStyleSheet()
    story = []
    
    # Custom styles
    primary_color = colors.HexColor('#1A365D') # Deep Navy
    secondary_color = colors.HexColor('#319795') # Teal
    neutral_dark = colors.HexColor('#2D3748') # Slate Dark
    bg_light = colors.HexColor('#F7FAFC') # Off-white
    accent_red = colors.HexColor('#E53E3E') # Red
    accent_green = colors.HexColor('#38A169') # Green
    
    title_style = ParagraphStyle(
        'CoverTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=32,
        leading=38,
        textColor=primary_color,
        alignment=TA_CENTER,
        spaceAfter=15
    )
    
    subtitle_style = ParagraphStyle(
        'CoverSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=16,
        leading=22,
        textColor=secondary_color,
        alignment=TA_CENTER,
        spaceAfter=40
    )
    
    section_heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=primary_color,
        spaceBefore=15,
        spaceAfter=15,
        keepWithNext=True
    )
    
    subheading_style = ParagraphStyle(
        'SubHeading',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor=secondary_color,
        spaceBefore=10,
        spaceAfter=8,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['BodyText'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=neutral_dark,
        spaceAfter=10
    )
    
    body_bold_style = ParagraphStyle(
        'CustomBodyBold',
        parent=body_style,
        fontName='Helvetica-Bold'
    )
    
    meta_label_style = ParagraphStyle(
        'MetaLabel',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        textColor=primary_color,
        alignment=TA_LEFT
    )
    
    meta_val_style = ParagraphStyle(
        'MetaValue',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=11,
        textColor=neutral_dark,
        alignment=TA_LEFT
    )
    
    motivation_style = ParagraphStyle(
        'Motivation',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=12,
        leading=18,
        textColor=primary_color,
        alignment=TA_CENTER,
        spaceBefore=15,
        spaceAfter=15
    )

    # ==========================================
    # COVER PAGE
    # ==========================================
    story.append(Spacer(1, 1.5 * inch))
    story.append(Paragraph("AI Personalized Learning Platform", title_style))
    story.append(Paragraph("STUDENT PERFORMANCE & REVISION REPORT", subtitle_style))
    
    # Horizontal line
    line_table = Table([[""]], colWidths=[500], rowHeights=[4])
    line_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), secondary_color),
        ('BOTTOMPADDING', (0,0), (-1,-1), 0),
        ('TOPPADDING', (0,0), (-1,-1), 0),
    ]))
    story.append(line_table)
    story.append(Spacer(1, 1.5 * inch))
    
    # Metadata Block
    meta_data = [
        [Paragraph("Student Name:", meta_label_style), Paragraph(student_name, meta_val_style)],
        [Paragraph("Assessment Date:", meta_label_style), Paragraph(assessment_date, meta_val_style)],
        [Paragraph("Source Document:", meta_label_style), Paragraph(filename, meta_val_style)],
        [Paragraph("Overall Score:", meta_label_style), Paragraph(f"<b>{overall_score}%</b>", meta_val_style)],
        [Paragraph("Answer Accuracy:", meta_label_style), Paragraph(f"<b>{accuracy_percentage}%</b>", meta_val_style)]
    ]
    meta_table = Table(meta_data, colWidths=[150, 250], rowHeights=[20]*5)
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), bg_light),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#E2E8F0')),
        ('PADDING', (0,0), (-1,-1), 10),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(meta_table)
    
    story.append(Spacer(1, 1.5 * inch))
    story.append(Paragraph("Generated by Antigravity AI Tutor System", ParagraphStyle('FooterTag', parent=styles['Normal'], fontSize=9, textColor=colors.gray, alignment=TA_CENTER)))
    story.append(PageBreak())

    # ==========================================
    # SECTION 1: PERFORMANCE ANALYTICS
    # ==========================================
    story.append(Paragraph("1. Performance Analytics", section_heading_style))
    
    # Score Callout Table
    score_summary_data = [
        [
            Paragraph("<font size=28 color='#1A365D'><b>" + str(overall_score) + "%</b></font><br/>Overall Score", ParagraphStyle('ScoreC', alignment=TA_CENTER)),
            Paragraph("<font size=28 color='#319795'><b>" + str(accuracy_percentage) + "%</b></font><br/>Accuracy", ParagraphStyle('AccC', alignment=TA_CENTER))
        ]
    ]
    score_table = Table(score_summary_data, colWidths=[240, 240])
    score_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), bg_light),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E0')),
        ('TOPPADDING', (0,0), (-1,-1), 15),
        ('BOTTOMPADDING', (0,0), (-1,-1), 15),
    ]))
    story.append(score_table)
    story.append(Spacer(1, 20))
    
    # Detailed counts table
    counts_data = [
        [Paragraph("<b>Metric</b>", body_bold_style), Paragraph("<b>Value</b>", body_bold_style)],
        [Paragraph("Total Concepts Assessed", body_style), Paragraph(str(total_questions), body_style)],
        [Paragraph("Correct Answers", body_style), Paragraph(f"<font color='#38A169'><b>{correct_answers}</b></font>", body_style)],
        [Paragraph("Partial Answers", body_style), Paragraph(f"<font color='#D69E2E'><b>{partial_answers}</b></font>", body_style)],
        [Paragraph("Incorrect Answers", body_style), Paragraph(f"<font color='#E53E3E'><b>{incorrect_answers}</b></font>", body_style)]
    ]
    counts_table = Table(counts_data, colWidths=[250, 150])
    counts_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#EDF2F7')),
        ('PADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(counts_table)
    story.append(Spacer(1, 20))
    
    # Strong & Weak Concepts List
    story.append(Paragraph("Concept Classification", subheading_style))
    
    strong_list_str = ", ".join(strong_concepts) if strong_concepts else "None identified"
    weak_list_str = ", ".join(weak_concepts) if weak_concepts else "None identified! Great job!"
    
    concept_list_data = [
        [Paragraph("<b>Strong Topics (Score >= 70%):</b>", meta_label_style), Paragraph(strong_list_str, body_style)],
        [Paragraph("<b>Weak Topics (Score &lt; 70%):</b>", ParagraphStyle('WeakLabel', parent=meta_label_style, textColor=accent_red),), Paragraph(weak_list_str, body_style)]
    ]
    concept_list_table = Table(concept_list_data, colWidths=[180, 320])
    concept_list_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(concept_list_table)
    story.append(PageBreak())

    # ==========================================
    # SECTION 2: PERSONALIZED STUDY RECOMMENDATIONS
    # ==========================================
    story.append(Paragraph("2. Personalized Study Plan", section_heading_style))
    
    priority_order = study_recommendations.get("priority_order", [])
    learning_path = study_recommendations.get("learning_path", [])
    est_time = study_recommendations.get("estimated_completion_time", "N/A")
    sched = study_recommendations.get("suggested_revision_schedule", "N/A")
    recommend_first = study_recommendations.get("recommend_first", "")
    
    if recommend_first:
        recommend_first_data = [[
            Paragraph(f"💡 <b>Start immediately with:</b> {recommend_first}<br/>Recommended revision path is organized below based on cognitive hierarchy and concept dependencies.", ParagraphStyle('RecFirst', parent=body_style, textColor=primary_color))
        ]]
        rf_table = Table(recommend_first_data, colWidths=[500])
        rf_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#EBF8FF')),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#BEE3F8')),
            ('PADDING', (0,0), (-1,-1), 10),
        ]))
        story.append(rf_table)
        story.append(Spacer(1, 15))

    story.append(Paragraph("Revision Schedule & Time Details", subheading_style))
    time_schedule_data = [
        [Paragraph("<b>Estimated Completion Time:</b>", body_bold_style), Paragraph(est_time, body_style)],
        [Paragraph("<b>Suggested Revision Cycle:</b>", body_bold_style), Paragraph(sched, body_style)]
    ]
    ts_table = Table(time_schedule_data, colWidths=[200, 300])
    ts_table.setStyle(TableStyle([
        ('LINEBELOW', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(ts_table)
    story.append(Spacer(1, 20))
    
    if priority_order:
        story.append(Paragraph("Study Priority Sequence", subheading_style))
        for i, item in enumerate(priority_order, 1):
            story.append(Paragraph(f"<b>{i}. {item}</b> (Focus on core components and practice exercises)", body_style))
        story.append(Spacer(1, 15))
        
    if learning_path:
        story.append(Paragraph("Recommended Learning Path Steps", subheading_style))
        for step in learning_path:
            story.append(Paragraph(f"• {step}", body_style))
            
    story.append(PageBreak())

    # ==========================================
    # SECTION 3: WEAK TOPICS NOTES
    # ==========================================
    story.append(Paragraph("3. Weak Topic Analysis & AI Notes", section_heading_style))
    story.append(Paragraph("This section contains detailed, student-specific tutoring notes generated by AI to help patch up gaps in understanding for topics with scored performance below 7.0/10.", body_style))
    story.append(Spacer(1, 15))
    
    if not weak_topics_details:
        story.append(Paragraph("Congratulations! There are no weak topics to document. You have achieved mastery across all concepts.", body_bold_style))
    else:
        for idx, wt in enumerate(weak_topics_details, 1):
            topic_name = wt.get("concept_name", "Unknown Concept")
            weakness_score = wt.get("weakness_score", 0.0)
            confidence_score = wt.get("confidence_score", 0.0)
            reason = wt.get("reason", "Needs review.")
            
            # Sub-heading for Topic
            story.append(Paragraph(f"3.{idx} Concept: {topic_name}", subheading_style))
            
            # Score details table
            score_details = [
                [Paragraph("<b>Weakness Score:</b>", body_bold_style), Paragraph(f"{round(weakness_score, 1)}/10", body_style),
                 Paragraph("<b>Confidence Level:</b>", body_bold_style), Paragraph(f"{round(confidence_score, 1)}%", body_style)]
            ]
            sd_table = Table(score_details, colWidths=[110, 110, 140, 140])
            sd_table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), bg_light),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CBD5E0')),
                ('PADDING', (0,0), (-1,-1), 6),
            ]))
            story.append(sd_table)
            story.append(Spacer(1, 10))
            
            story.append(Paragraph(f"<b>Diagnosis:</b> {reason}", body_style))
            
            # Common mistakes & prerequisites
            common_mistakes = wt.get("common_mistakes", [])
            missing_prereqs = wt.get("missing_prerequisites", [])
            
            mistakes_text = " • " + "<br/> • ".join(common_mistakes) if common_mistakes else "None listed."
            prereqs_text = " • " + "<br/> • ".join(missing_prereqs) if missing_prereqs else "None listed."
            
            cmp_data = [
                [Paragraph("<b>Common Pitfalls & Mistakes:</b>", body_bold_style), Paragraph("<b>Missing Prerequisites:</b>", body_bold_style)],
                [Paragraph(mistakes_text, body_style), Paragraph(prereqs_text, body_style)]
            ]
            cmp_table = Table(cmp_data, colWidths=[240, 240])
            cmp_table.setStyle(TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#EDF2F7')),
                ('PADDING', (0,0), (-1,-1), 8),
            ]))
            story.append(cmp_table)
            story.append(Spacer(1, 15))
            
            # Keywords and Formulas
            kw_list = wt.get("important_keywords", [])
            formulas = wt.get("important_formulas", [])
            
            if kw_list:
                story.append(Paragraph(f"<b>Important Keywords:</b> {', '.join(kw_list)}", body_style))
            if formulas:
                formula_text = "<br/>".join(formulas)
                story.append(Paragraph(f"<b>Mathematical Equations / Syntaxes:</b><br/>{formula_text}", body_style))
            
            # Real-world examples
            examples = wt.get("real_world_examples", [])
            if examples:
                story.append(Paragraph("<b>Real-World Analogy & Examples:</b>", body_bold_style))
                for ex in examples:
                    story.append(Paragraph(f"• {ex}", body_style))
                story.append(Spacer(1, 10))

            # Full revision notes
            notes = wt.get("notes")
            if notes and isinstance(notes, dict):
                story.append(Paragraph(f"<b>Revision Notes: {notes.get('title', topic_name)}</b>", body_bold_style))
                story.append(Paragraph(f"<i>Beginner-Friendly Explanation:</i> {notes.get('beginner_explanation', '')}", body_style))
                story.append(Paragraph(f"<i>Detailed Concepts Breakdown:</i> {notes.get('detailed_explanation', '')}", body_style))
                
                key_pts = notes.get("key_points", [])
                if key_pts:
                    story.append(Paragraph("<b>Key Takeaways:</b>", body_bold_style))
                    for pt in key_pts:
                        story.append(Paragraph(f"  - {pt}", body_style))
                
                tricks = notes.get("memory_tricks", "")
                if tricks:
                    story.append(Paragraph(f"💡 <b>Memory Trick / Mnemonic:</b> {tricks}", ParagraphStyle('MnemonicStyle', parent=body_style, textColor=colors.HexColor('#2B6CB0'))))
                
                q_interviews = notes.get("interview_questions", [])
                if q_interviews:
                    story.append(Paragraph("<b>Conceptual / Interview Questions:</b>", body_bold_style))
                    for q_i in q_interviews:
                        story.append(Paragraph(f"• {q_i}", body_style))
                
                summary = notes.get("revision_summary", "")
                if summary:
                    story.append(Paragraph(f"<b>Revision Summary:</b> {summary}", body_style))
            
            # Revision Checklist
            checklist = wt.get("revision_checklist", [])
            if checklist:
                story.append(Spacer(1, 5))
                story.append(Paragraph("<b>Topic Revision Checklist:</b>", body_bold_style))
                for item in checklist:
                    story.append(Paragraph(f"[  ]  {item}", body_style))
                    
            # Practice Question
            practice_q = wt.get("practice_question") or wt.get("practice_questions")
            # Fallback check if it is nested or exists
            if practice_q and isinstance(practice_q, dict):
                story.append(Spacer(1, 5))
                story.append(Paragraph("<b>Practice Exercise:</b>", body_bold_style))
                story.append(Paragraph(practice_q.get("question", "N/A"), body_style))
                opts = practice_q.get("options")
                if opts:
                    story.append(Paragraph(f"Options: {', '.join(opts)}", body_style))
                story.append(Paragraph(f"<b>Correct Answer Key:</b> {practice_q.get('correct_answer', 'N/A')}", body_style))
                
            story.append(Spacer(1, 20))
            story.append(PageBreak())

    # ==========================================
    # SECTION 4: FINAL MOTIVATION
    # ==========================================
    story.append(Spacer(1, 1.5 * inch))
    story.append(Paragraph("Final Notes & Motivation", section_heading_style))
    story.append(Spacer(1, 15))
    story.append(Paragraph(final_motivation_message, motivation_style))
    story.append(Spacer(1, 30))
    
    # Simple motivation signature block
    sig_data = [[
        Paragraph("<b>Your AI Personal Tutor</b><br/>Adaptive AI Personalized Learning Platform Team", ParagraphStyle('Sig', alignment=TA_CENTER))
    ]]
    sig_table = Table(sig_data, colWidths=[300])
    sig_table.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,-1), 0.5, colors.gray),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('PADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(sig_table)
    
    # Build PDF doc
    doc.build(story)
    
    return output_path
