"""Query thống kê mới nhất cho 14 đặc trưng từ DB.

Cập nhật phần 1.4 của báo cáo với giá trị trung bình thực tế trên 500 file.
"""

import sys
sys.path.insert(0, "/app")

import os
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search")

from sqlalchemy import create_engine, text

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL)
with engine.connect() as conn:
    row = conn.execute(
        text("""
            SELECT
                COUNT(*) FILTER (WHERE formant_f1_hz IS NOT NULL AND jitter_pct IS NOT NULL) AS done,
                COUNT(*) FILTER (WHERE formant_f1_hz IS NULL) AS missing,
                COUNT(*) AS total,
                ROUND(AVG(pitch_mean_hz)::numeric, 1) AS avg_pitch,
                ROUND(AVG(pitch_std_hz)::numeric, 1) AS avg_pitch_std,
                ROUND(AVG(rms_energy)::numeric, 3) AS avg_rms,
                ROUND(AVG(spectral_centroid_hz)::numeric, 0) AS avg_centroid,
                ROUND(AVG(speaking_rate_wpm)::numeric, 1) AS avg_wpm,
                ROUND(AVG(zcr_mean)::numeric, 3) AS avg_zcr,
                ROUND(AVG(spectral_rolloff_hz)::numeric, 0) AS avg_rolloff,
                ROUND(AVG(spectral_bandwidth_hz)::numeric, 0) AS avg_bandwidth,
                ROUND(AVG(formant_f1_hz)::numeric, 0) AS avg_f1,
                ROUND(AVG(formant_f2_hz)::numeric, 0) AS avg_f2,
                ROUND(AVG(formant_f3_hz)::numeric, 0) AS avg_f3,
                ROUND(AVG(formant_f4_hz)::numeric, 0) AS avg_f4,
                ROUND(AVG(jitter_pct)::numeric, 2) AS avg_jitter,
                ROUND(AVG(shimmer_pct)::numeric, 2) AS avg_shimmer,
                ROUND(AVG(hnr_db)::numeric, 2) AS avg_hnr
            FROM audio_features
        """)
    ).mappings().one()

print(f"Total: {row['total']}, Fully extracted: {row['done']}, Missing: {row['missing']}")
print()
print(f"pitch_mean_hz:    {row['avg_pitch']} Hz")
print(f"pitch_std_hz:     {row['avg_pitch_std']} Hz")
print(f"rms_energy:       {row['avg_rms']}")
print(f"spectral_centroid_hz: {row['avg_centroid']} Hz")
print(f"speaking_rate_wpm:    {row['avg_wpm']} wpm")
print(f"zcr_mean:         {row['avg_zcr']}")
print(f"spectral_rolloff_hz: {row['avg_rolloff']} Hz")
print(f"spectral_bandwidth_hz: {row['avg_bandwidth']} Hz")
print(f"formant_f1_hz:    {row['avg_f1']} Hz")
print(f"formant_f2_hz:    {row['avg_f2']} Hz")
print(f"formant_f3_hz:    {row['avg_f3']} Hz")
print(f"formant_f4_hz:    {row['avg_f4']} Hz")
print(f"jitter_pct:       {row['avg_jitter']} %")
print(f"shimmer_pct:      {row['avg_shimmer']} %")
print(f"hnr_db:           {row['avg_hnr']} dB")