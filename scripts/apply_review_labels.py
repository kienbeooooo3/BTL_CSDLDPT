"""Apply transcript-based review labels to the 50-row topic review sample."""

import csv
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

REVIEW_PATH = Path("/app/dataset/metadata/topic_manual_review.csv")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)

LABELS = {
    "LorettaNapoleoni_2009G": ("Society", "Terrorism, radicalization and their social causes."),
    "JosephNye_2010G": ("Society", "Global power, foreign policy and international relations."),
    "CameronSinclair_2009G": ("Society", "Architecture linked to migrant workers and human rights."),
    "JulianTreasure_2009G": ("Psychology", "How sound changes productivity, behavior and wellbeing."),
    "MattRidley_2010G": ("Business", "Innovation and exchange of ideas drive economic progress."),
    "MartinJacques_2010S": ("Society", "China's rise and the changing global order."),
    "ArthurGanson_2004": ("Culture", "Kinetic machines presented as artistic works."),
    "JillSobuleandJuliaSweeneySHOW_2007": ("Culture", "A music and comedy stage performance."),
    "JoseAntonioAbreu_2009": ("Culture", "Music and orchestras used for social development."),
    "KRamdas_2009I": ("Society", "Women, tradition, equality and social change."),
    "HectorRuiz_2007G": ("Education", "Technology initiatives intended to improve education access."),
    "JohnWooden_2001": ("Personal development", "Coaching lessons about success and potential."),
    "IanDunbar_2007P": ("Psychology", "Dog behavior, reinforcement and training principles."),
    "CliffordStoll_2006": ("Education", "Reflections on schools, science and learning."),
    "EvelynGlennie_2003": ("Culture", "Music, listening, acoustics and experiencing sound."),
    "JohnKasaona_2010": ("Environment", "Community-led wildlife conservation in Namibia."),
    "BlaiseAguerayArcas_2010": ("Technology", "Digital maps, imagery and Photosynth software."),
    "LewisPugh_2009G": ("Environment", "Climate change and coordinated emissions action."),
    "JamesHowardKunstler_2004": ("Environment", "Urban sprawl, public space and sustainable planning."),
    "DanPhillips_2010X": ("Environment", "Housing built from waste and reused materials."),
    "KimGorgens_2010X": ("Health", "Child concussion and traumatic brain injury."),
    "KeithBellows_2002": ("Culture", "Travel narrative and cross-cultural experiences."),
    "EllenGustafson_2010X": ("Health", "Hunger, food systems and school meals."),
    "HansRosling_2009": ("Health", "HIV prevalence and global public-health data."),
    "MazJobrani_2010G": ("Culture", "Comedy about Iranian identity and stereotypes."),
    "MenaTrott_2006": ("Technology", "Blogs, online publishing and digital communities."),
    "MarisaFickJordan_2007G2": ("Business", "A craft enterprise supporting rural wire weavers."),
    "HisHolinessTheKarmapa_2009I": ("Personal development", "Responsibility, values and compassionate leadership."),
    "MarcPachter_2008P": ("Culture", "Interviews with notable artists and cultural figures."),
    "JuliaSweeney_2006": ("Personal development", "A personal journey questioning childhood beliefs."),
    "JonathanKlein_2010U": ("Culture", "The emotional and social power of photography."),
    "MalcolmGladwell_2004": ("Business", "Consumer preference, product variety and marketing research."),
    "DanDennett_2003": ("Psychology", "Visual perception, consciousness and change blindness."),
    "FeisalAbdulRauf_2009P": ("Culture", "Religious teachings about compassion."),
    "BreneBrown_2010X": ("Psychology", "Vulnerability, shame, fear and human connection."),
    "ChristopherMcDougall_2010X": ("Health", "Endurance running and human physical ability."),
    "CarterEmmart_2010": ("Science", "Astronomy and visualization of the known universe."),
    "BeauLotto_2009G": ("Psychology", "Context, color and visual perception."),
    "JeffHawkins_2003": ("Science", "A scientific theory of brain memory and intelligence."),
    "MaryRoach_2009": ("Health", "Physiology and neuroscience of sexual response."),
    "DanDennett_2006": ("Society", "Ideas, religion and cultural transmission through memes."),
    "JacquelineNovogratz_2005G": ("Society", "Aid, poverty and social impact."),
    "MechaiViravaidya_2010X": ("Health", "Family planning, contraception and public health."),
    "ChrisAbani_2008": ("Society", "Humanity, community and moral stories through Ubuntu."),
    "BenCameron_2010X": ("Culture", "The future of performing arts in a digital society."),
    "EthanZuckerman_2010G": ("Technology", "Internet communities and global digital connections."),
    "EricGiler_2009G": ("Technology", "Wireless electricity and alternatives to batteries."),
    "JamaisCascio_2006": ("Environment", "Clean energy, efficient transport and sustainable design."),
    "JonathanZittrain_2009G": ("Technology", "Internet openness, participation and generative systems."),
    "ChristopherPoole_2010": ("Technology", "Online identity, memes and internet communities."),
}


def main():
    with REVIEW_PATH.open(encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))

    for row in rows:
        manual_topic, evidence = LABELS[row["external_id"]]
        row["manual_topic"] = manual_topic
        row["is_correct"] = "1" if row["predicted_topic"] == manual_topic else "0"
        row["notes"] = f"AI-assisted transcript review: {evidence}"

    with REVIEW_PATH.open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    correct = sum(row["is_correct"] == "1" for row in rows)
    engine = create_engine(DATABASE_URL)
    with engine.begin() as connection:
        topic_ids = dict(connection.execute(text("SELECT name, id FROM topics")).all())
        for row in rows:
            connection.execute(
                text(
                    """
                    UPDATE audio_files
                    SET topic_id = :topic_id
                    WHERE external_id = :external_id
                    """
                ),
                {
                    "topic_id": topic_ids[row["manual_topic"]],
                    "external_id": row["external_id"],
                },
            )

    summary = {
        "review_method": "AI-assisted transcript review",
        "sample_selection": "Five lowest-margin talks per predicted topic",
        "sample_size": len(rows),
        "correct": correct,
        "incorrect": len(rows) - correct,
        "accuracy": correct / len(rows),
        "manual_corrections_applied": len(rows) - correct,
    }
    summary_path = REVIEW_PATH.parent / "topic_review_report.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Reviewed {len(rows)} talks")
    print(f"Correct predictions: {correct}/{len(rows)} ({correct / len(rows):.1%})")
    print(f"Applied {len(rows) - correct} manual corrections to the database")
    print(f"Saved review summary to {summary_path}")


if __name__ == "__main__":
    main()
