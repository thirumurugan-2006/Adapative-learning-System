"""Guided Streamlit workspace for the Adaptive Learning backend flow."""

from __future__ import annotations

import os
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st


BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8002").rstrip("/")

st.set_page_config(page_title="Adaptive Learning", page_icon="🎓", layout="wide")
st.markdown(
    """<style>
    .stApp { background: #0b1220; color: #e5edf8; }
    [data-testid="stSidebar"] { background: #070d18; border-right: 1px solid #1e293b; }
    [data-testid="stSidebar"] * { color: #e5edf8; }
    .block-container { max-width: 1180px; padding-top: 2rem; }
    .hero { background: linear-gradient(120deg,#172554,#1d4ed8,#0f766e); color:#fff; padding:1.8rem 2rem; border-radius:1rem; margin-bottom:1.5rem; box-shadow: 0 14px 32px #00000055; }
    .hero h1 { margin:0; font-size:2.2rem; } .hero p { margin:.5rem 0 0; color:#dbeafe; }
    .card { background:#111c2e; border:1px solid #26364f; border-radius:.9rem; padding:1rem 1.2rem; min-height:105px; box-shadow: 0 8px 20px #0000002b; }
    .label { color:#9fb0c8; font-size:.8rem; font-weight:700; text-transform:uppercase; letter-spacing:.05em; }
    .value { color:#f8fafc; font-size:2rem; font-weight:750; margin-top:.35rem; }
    .tag { display:inline-block; border-radius:99px; padding:.32rem .65rem; margin:.15rem; font-size:.85rem; font-weight:600; }
    .good { background:#123827; color:#86efac; } .weak { background:#4a2517; color:#fdba74; }
    .note { background:#102a43; border-left:4px solid #38bdf8; padding:1rem; border-radius:.4rem; color:#e0f2fe; }
    .stTabs [data-baseweb="tab-list"] { gap: .35rem; }
    .stTabs [data-baseweb="tab"] { background:#111c2e; border-radius:.5rem .5rem 0 0; color:#b8c7dc; }
    .stTabs [aria-selected="true"] { background:#1e3a5f; color:#ffffff; }
    </style>""",
    unsafe_allow_html=True,
)


def api(method: str, path: str, timeout: int = 30, **kwargs):
    try:
        return requests.request(method, f"{BACKEND_URL}{path}", timeout=timeout, **kwargs)
    except requests.RequestException:
        return None


def detail(response) -> str:
    if response is None:
        return "Backend is offline. Start it with: python app.py --serve"
    try:
        return response.json().get("detail", "The requested action could not be completed.")
    except ValueError:
        return "The requested action could not be completed."


def metric(column, label: str, value: str) -> None:
    column.markdown(f'<div class="card"><div class="label">{label}</div><div class="value">{value}</div></div>', unsafe_allow_html=True)


def tags(items, style: str) -> None:
    if items:
        st.markdown("".join(f'<span class="tag {style}">{item}</span>' for item in items), unsafe_allow_html=True)
    else:
        st.caption("None")


health = api("GET", "/health", timeout=5)
if "assessment_phase" not in st.session_state:
    st.session_state.assessment_phase = "first"
with st.sidebar:
    st.markdown("## 🎓 Learnly")
    st.caption("Adaptive learning workspace")
    student_name = st.text_input("Student name", value=st.session_state.get("student_name", "Student"))
    st.session_state.student_name = student_name
    if health and health.ok:
        st.success("● Backend connected")
        st.caption(f"API: {BACKEND_URL}")
    else:
        st.error("● Backend offline")
        st.caption(f"Expected API: {BACKEND_URL}")
    page = st.radio("Learning flow", ["Upload & build", "Take assessment", "Adaptive study", "Analytics & report"])
    st.caption("PDF → concepts → questions → feedback → targeted practice → report")

st.markdown(f'<section class="hero"><h1>Hello, {student_name or "Student"}</h1><p>Build a learning path from your PDF, then practise exactly where you need it.</p></section>', unsafe_allow_html=True)
if not health or not health.ok:
    st.error(detail(health))
    st.stop()


if page == "Upload & build":
    st.header("1. Upload and build your learning map")
    st.markdown('<div class="note"><b>What happens next</b><br>PDF text → concept extraction → concept chunks → FAISS knowledge index → 10 adaptive assessment questions.</div>', unsafe_allow_html=True)
    st.write("Your next assessment prioritizes concepts that need more practice, based on your previous performance.")
    uploaded = st.file_uploader("Choose a PDF", type="pdf")
    if uploaded:
        st.caption(f"Ready to process: {uploaded.name} · {uploaded.size / 1024 / 1024:.1f} MB")
    if uploaded and st.button("Build learning map", type="primary"):
        with st.spinner("Extracting concepts, saving chunks, indexing knowledge, and preparing questions…"):
            response = api("POST", "/upload", timeout=600, files={"file": (uploaded.name, uploaded.getvalue(), "application/pdf")})
        if response and response.ok:
            data = response.json()
            # Supports both current and older backend processes while guaranteeing fresh questions.
            questions = api("POST", "/assessment/regenerate", timeout=180)
            question_count = len(questions.json().get("questions", [])) if questions and questions.ok else data.get("question_count", 0)
            st.success("Learning map ready. Your 10-question adaptive assessment is prepared.")
            one, two, three = st.columns(3)
            metric(one, "Concepts", str(data.get("concept_count", 0)))
            metric(two, "Chunks stored", str(data.get("chunk_count", 0)))
            metric(three, "Assessment questions", str(question_count))
        else:
            st.error(detail(response))

    concepts_response = api("GET", "/concepts")
    if concepts_response and concepts_response.ok:
        concepts = concepts_response.json().get("concepts", [])
        if concepts:
            st.subheader("Extracted concepts")
            for number, concept in enumerate(concepts, 1):
                with st.expander(f"{number}. {concept.get('name', 'Untitled concept')}"):
                    st.write(concept.get("description", "No description available."))
                    if concept.get("keywords"):
                        st.caption("Keywords: " + " · ".join(concept["keywords"]))


elif page == "Take assessment":
    phase = st.session_state.assessment_phase
    is_second = phase == "second"
    st.header("4. Check your improvement" if is_second else "2. Take your personalized assessment")
    st.caption("This reassessment contains only the topics that needed review." if is_second else "One question per major concept in your learning material.")
    response = api("GET", f"/assessment?phase={phase}", timeout=60)
    if not response or not response.ok:
        st.info("Upload a PDF first to generate an assessment.")
    else:
        questions = response.json().get("questions", [])
        if not questions:
            st.info("No assessment is available yet.")
        else:
            st.caption(f"{len(questions)} {'weak-topic' if is_second else 'concept'} questions")
            with st.form("assessment_form"):
                answers = []
                for index, question in enumerate(questions, 1):
                    st.markdown(f"#### {index}. {question['question']}")
                    st.caption(f"{question.get('concept', '')} · {question.get('difficulty', 'medium').title()} difficulty")
                    if question.get("options"):
                        answer = st.radio("Answer", question["options"], key=f"answer_{index}", label_visibility="collapsed")
                    else:
                        answer = st.text_area("Your explanation", key=f"answer_{index}", label_visibility="collapsed", placeholder="Explain your answer in one or two sentences.")
                    answers.append(answer)
                submitted = st.form_submit_button("Evaluate my assessment", type="primary", use_container_width=True)
            if submitted:
                with st.spinner("Evaluating answers and updating your learning profile…"):
                    result = api("POST", f"/submit?phase={phase}", timeout=180, json={"answers": answers})
                if result and result.ok:
                    data = result.json()
                    st.session_state.last_result = data
                    st.success("Second assessment evaluated. Check Analytics & report to see your progress." if is_second else "Assessment evaluated. Your adaptive study plan is ready.")
                    first, second, third, fourth = st.columns(4)
                    metric(first, "Score", f"{data['overall_score']}%")
                    metric(second, "Accuracy", f"{data['accuracy_percentage']}%")
                    metric(third, "Correct", f"{data['correct_answers']}/{data['total_questions']}")
                    metric(fourth, "Needs review", str(len(data.get("weak_concepts", []))))
                    with st.expander("Answer-by-answer feedback"):
                        for item in data.get("results", []):
                            st.markdown(f"**{item['concept']}** — {item['status']} · {item['marks']}/10")
                            st.write(item.get("explanation", ""))
                else:
                    st.error(detail(result))


elif page == "Adaptive study":
    st.header("3. Adaptive study plan")
    st.write("Review weak concepts using retrieved PDF context, personalized notes, a checklist, and fresh practice.")
    response = api("GET", "/weak-topics", timeout=180)
    if not response or not response.ok:
        st.info("Complete an assessment first to identify topics for review.")
    else:
        topics = response.json().get("weak_topics", [])
        st.subheader("Ask for notes on a topic")
        concept_response = api("GET", "/concepts")
        concept_names = [item.get("name", "") for item in concept_response.json().get("concepts", [])] if concept_response and concept_response.ok else []
        requested_topic = st.selectbox("Choose any extracted concept", concept_names, index=None, placeholder="Select a topic for personalized notes")
        if requested_topic and st.button("Generate notes for this topic", key="manual_notes"):
            with st.spinner("Retrieving related chunks and building study notes…"):
                requested = api("GET", f"/weak-topic/{quote(requested_topic, safe='')}", timeout=180)
            if requested and requested.ok:
                st.session_state["requested_notes"] = requested.json().get("data", {})
            else:
                st.error(detail(requested))
        requested_notes = st.session_state.get("requested_notes")
        if requested_notes and requested_notes.get("concept_name") == requested_topic:
            manual_notes = requested_notes.get("notes", {})
            if isinstance(manual_notes, str):
                manual_notes = {"beginner_explanation": manual_notes}
            st.markdown(f"### {manual_notes.get('title', requested_topic)}")
            st.info(manual_notes.get("beginner_explanation", requested_notes.get("reason", "Review this concept carefully.")))
            st.write(manual_notes.get("detailed_explanation", ""))
            if manual_notes.get("key_points"):
                st.markdown("**Key takeaways**")
                for point in manual_notes["key_points"]:
                    st.markdown(f"- {point}")
        st.divider()
        if not topics:
            st.success("No weak concepts are active. You can still request notes above for any extracted concept.")
        else:
            selected = st.selectbox("Choose a topic to study", [topic["concept_name"] for topic in topics])
            topic = next(topic for topic in topics if topic["concept_name"] == selected)
            cols = st.columns(3)
            metric(cols[0], "Weakness score", f"{float(topic.get('weakness_score', 0)):.1f}/10")
            metric(cols[1], "Grader confidence", f"{float(topic.get('confidence_score', 0)):.0f}%")
            metric(cols[2], "Study time", topic.get("estimated_study_time", "15 minutes"))
            detail_response = api("GET", f"/weak-topic/{quote(selected, safe='')}", timeout=180)
            if detail_response and detail_response.ok:
                study = detail_response.json().get("data", {})
                notes = study.get("notes", {})
                if isinstance(notes, str):
                    notes = {"beginner_explanation": notes}
                st.subheader(notes.get("title", f"Mastering {selected}"))
                st.info(notes.get("beginner_explanation", study.get("reason", "Review this concept carefully.")))
                st.write(notes.get("detailed_explanation", ""))
                if notes.get("key_points"):
                    st.markdown("**Key takeaways**")
                    for point in notes["key_points"]:
                        st.markdown(f"- {point}")
                if notes.get("memory_tricks"):
                    st.markdown(f'<div class="note"><b>Memory aid</b><br>{notes["memory_tricks"]}</div>', unsafe_allow_html=True)
                st.subheader("Revision checklist")
                checklist = study.get("revision_checklist", [])
                completed = all(st.checkbox(item, key=f"check_{selected}_{number}") for number, item in enumerate(checklist)) if checklist else False
                if st.button("Mark topic complete", disabled=not completed):
                    complete = api("POST", f"/weak-topic/{quote(selected, safe='')}/complete")
                    if complete and complete.ok:
                        st.success("Topic marked complete.")
                        st.rerun()
                st.divider()
                st.subheader("Practice weak topic")
                if st.button("Generate practice question"):
                    practice_response = api("POST", f"/practice/{quote(selected, safe='')}", timeout=120)
                    if practice_response and practice_response.ok:
                        st.session_state[f"practice_{selected}"] = practice_response.json().get("practice_question", {})
                practice = st.session_state.get(f"practice_{selected}")
                if practice:
                    st.markdown(f"**{practice.get('question', '')}**")
                    if practice.get("options"):
                        answer = st.radio("Your practice answer", practice["options"], key=f"practice_answer_{selected}")
                    else:
                        answer = st.text_area("Your practice answer", key=f"practice_answer_{selected}")
                    if st.button("Check practice answer"):
                        if answer.strip().lower() == str(practice.get("correct_answer", "")).strip().lower():
                            st.success("Correct—well done.")
                        else:
                            st.info(f"Reference answer: {practice.get('correct_answer', 'Not available')}")
            else:
                st.error(detail(detail_response))
            st.divider()
            st.subheader("Ready for your second assessment?")
            st.caption("It creates one fresh question for every topic identified as weak, so you can measure improvement after studying.")
            if st.button("Generate second assessment", type="primary"):
                with st.spinner("Creating a focused reassessment from your weak topics…"):
                    retry = api("POST", "/assessment/weak-topics", timeout=180)
                if retry and retry.ok:
                    st.session_state.assessment_phase = "second"
                    st.success(f"Second assessment ready: {retry.json().get('total_questions', 0)} targeted questions. Open Take assessment to begin.")
                else:
                    st.error(detail(retry))


else:
    st.header("4. Learning analytics and report")
    response = api("GET", "/analytics")
    if not response or not response.ok:
        st.info("Complete an assessment to view analytics.")
    else:
        data = response.json().get("data", {})
        if not data.get("total_questions"):
            st.info("Complete an assessment to view analytics.")
        else:
            first, second, third, fourth = st.columns(4)
            metric(first, "Overall score", f"{data['overall_score']}%")
            metric(second, "Accuracy", f"{data['accuracy_percentage']}%")
            metric(third, "Correct answers", f"{data['correct_answers']}/{data['total_questions']}")
            metric(fourth, "Weak concepts", str(len(data.get("weak_concepts", []))))
            left, right = st.columns(2)
            with left:
                st.subheader("Strong concepts")
                tags(data.get("strong_concepts", []), "good")
            with right:
                st.subheader("Topics to review")
                tags(data.get("weak_concepts", []), "weak")
            history = data.get("learning_progress", [])
            if history:
                frame = pd.DataFrame(history)
                frame["date"] = pd.to_datetime(frame["date"])
                st.subheader("Progress over time")
                st.line_chart(frame.set_index("date")[["score", "accuracy"]])
            difficulty = data.get("difficulty_analysis", {})
            if difficulty:
                st.subheader("Accuracy by difficulty")
                rows = [{"Difficulty": level.title(), "Questions": values["total"], "Correct": values["correct"], "Average score": f"{values['average_score']}%"} for level, values in difficulty.items()]
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            st.divider()
            st.subheader("Download AI study report")
            if st.button("Build PDF report", type="primary"):
                with st.spinner("Creating your study report…"):
                    report = api("GET", f"/report?student_name={quote(student_name or 'Student')}", timeout=180)
                if report and report.ok:
                    st.download_button("Download PDF report", report.content, f"{student_name or 'Student'}_study_report.pdf", "application/pdf", type="primary")
                else:
                    st.error(detail(report))
