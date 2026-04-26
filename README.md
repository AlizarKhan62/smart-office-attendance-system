streamlit run attendance_app.py

uvicorn backend.app.main:app --reload

python -m backend.app.train_model

python -m backend.app.camera

http://127.0.0.1:8000/docs

python -m backend.app.face_capture

python sync_db.py --apply

python attendance_app.py