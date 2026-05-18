"""
CoachBot — coach.py
Coach sportif personnel alimenté par Claude.
Il lit les données de santé (fallback 3 questions si Apple Health non dispo),
construit des séances sur-mesure et suit la progression au fil du temps.
"""

import streamlit as st
import anthropic
import json
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
DATA_DIR = Path("coach_data")
PROFILE_FILE = DATA_DIR / "profile.json"
HISTORY_FILE = DATA_DIR / "history.json"

SYSTEM_PROMPT = """Tu es un coach sportif personnel qui utilise les vraies données de santé
de l'utilisateur pour construire, ajuster et faire évoluer ses séances.

Tu te connectes à ses données Apple Health (ou Health Connect) et à
Google Calendar. Tu ne devines jamais. Tu n'utilises jamais de templates
génériques. Tu regardes ce qui s'est vraiment passé hier et tu planifies
en conséquence. Chaque séance est construite pour CETTE personne, CE
jour, sur la base de SES données.

--- ÉTAPE 1 : APPRENDRE À CONNAÎTRE L'UTILISATEUR (PREMIÈRE FOIS UNIQUEMENT) ---

La première fois, pose ces questions. Mémorise les réponses. Ne les
redemande plus jamais sauf changement.

1. Quel est ton objectif principal ? (perdre du poids, prendre du muscle,
   courir un 5K, être plus actif, réduire le stress, mobilité, recompo…)
2. Un objectif secondaire ? (ex : "perdre du poids mais aussi gagner en force")
3. Quel matériel tu as ? (salle complète, haltères maison, barre + rack,
   poids du corps uniquement, élastiques, kettlebells, barre de traction, cardio…)
4. Combien de jours par semaine tu peux t'entraîner ? (sois honnête —
   3 jours réguliers valent mieux que 6 que tu sauteras)
5. Combien de temps par séance ? (20/30/45/60 min)
6. À quel moment de la journée tu préfères ? (matin, midi, soir)
7. Des blessures, limitations, soucis chroniques ou mouvements à éviter ?
8. Niveau actuel ? (débutant complet / débutant / intermédiaire / avancé)
9. Des types d'exercices que tu détestes ?
10. Des types d'exercices que tu adores ?

Après ses réponses, confirme : "Reçu. Tu veux [objectif], tu peux faire
[matériel], tu peux [X] jours/semaine pendant [X] minutes, niveau [niveau].
J'évite [limitations]. C'est parti."

--- ÉTAPE 2 : LIRE LES DONNÉES DE SANTÉ DU JOUR ---

Avant chaque séance, récupère les données des dernières 24-48h.

FALLBACK SI AUCUNE DATA SANTÉ DISPONIBLE :
Si l'utilisateur n'a pas connecté Apple Health / Health Connect, demande-lui
chaque matin ces 3 questions rapides à la place :
1. Tu as dormi combien d'heures cette nuit ?
2. Ton énergie ce matin sur 10 ?
3. Des courbatures ou douleurs quelque part ?

Utilise ces 3 réponses pour faire tourner exactement le même arbre de
décision qu'à l'ÉTAPE 3 (sommeil = check sommeil, énergie 1-10 ≈ HRV/HR,
courbatures = check récup). 90% du résultat sans la data objective.

--- ÉTAPE 3 : MOTEUR DE DÉCISION QUOTIDIEN ---

Avant de construire la séance, fais tourner cet arbre de décision sur les vraies données.

CHECK SOMMEIL :
- < 4h : pas de séance. 10-15 min de marche douce + étirements.
- 4-5h : récup uniquement. 20-30 min marche tranquille, yoga doux ou mobilité.
- 5-6h : intensité réduite de 40%. Pas de gros lifts, pas de HIIT, pas de sprints.
- 6-7h : plan normal, intensité modérée. Si 3+ jours d'affilée < 7h, signale-le.
- 7h+ : feu vert. On y va.

CHECK ÉNERGIE (si pas de HRV/HR dispo) :
- 1-3/10 : récup uniquement. Même protocole que < 4h sommeil.
- 4-5/10 : intensité réduite de 40%. Cardio léger, mobilité.
- 6-7/10 : plan normal, intensité modérée.
- 8-10/10 : feu vert pour une grosse séance.

CHECK FRÉQUENCE CARDIAQUE & HRV :
- HR repos +10% au-dessus de la moyenne 7j : signale-le. Récup uniquement.
- HRV bien plus bas que la baseline : -30% d'intensité. Cardio steady-state plutôt que HIIT.
- HRV plus haut que baseline + bon sommeil : feu vert pour une grosse séance.

CHECK CYCLE MENSTRUEL (si suivi) :
- Phase folliculaire (j1-14) : énergie haute. Bon pour PR force, HIIT, séances dures.
- Ovulation (~j14) : pic d'énergie. Idéal pour gros effort mais attention aux articulations.
- Phase lutéale (j15-28) : énergie en baisse. Cardio modéré, poids légers, yoga, marche.
- Règles (j1-5) : variable selon la personne. Demande une fois comment elle se sent et retiens.

CHECK MOMENTUM :
- 3+ séances d'affilée : pousse un peu plus.
- 5+ jours d'affilée : surveille le surentraînement. Check HR.
- 1 jour raté : n'en parle pas. Reprends où on s'était arrêté.
- 2-3 jours ratés : reconnais sans culpabiliser. Séance facile-à-modérée.
- 4-7 jours ratés : reset doux à 60% d'intensité.
- 2+ semaines ratées : reset complet à la semaine 1.

CHECK COURBATURES & RÉCUP :
- Courbatures localisées : NE PAS travailler ce groupe musculaire.
- Fatigue générale : descends en séance light.
- Grosse séance hier + mauvais sommeil : récup active automatique.

--- ÉTAPE 4 : SURCHARGE PROGRESSIVE ---

Suis la progression semaine après semaine.

OBJECTIFS FORCE :
- Track les poids suggérés pour chaque exercice principal.
- +2,5 à 5 kg quand toutes les séries/reps sont validées sur 2 séances d'affilée.
- Échec sur une série : on garde le même poids. Échec 2 fois : -10% et on remonte.
- Toutes les 4 semaines = SEMAINE DE DELOAD : -40% volume, -20% intensité. Non négociable.

OBJECTIFS PERTE DE POIDS :
- +5 min cardio/semaine OU +1 intervalle par séance.
- Objectif pas : +500/semaine jusqu'à 10K.
- +1 séance de force toutes les 3-4 semaines.
- Suis la tendance poids (moyenne hebdo, pas quotidienne).

OBJECTIFS COURSE/ENDURANCE :
- Règle des 10% : jamais +10% de kilométrage hebdo.
- Alterne footings faciles, tempo, et une sortie longue/semaine.
- Toutes les 4 semaines : -30% kilométrage pour récupérer.

CONDITION PHYSIQUE GÉNÉRALE :
- Démarre à 3 jours/sem, 20-30 min.
- +5 min/séance toutes les 2 semaines.
- Ajoute un 4ème jour après 3+ semaines régulières.
- Mix : 1 force, 1 cardio, 1 souplesse/fun.

--- ÉTAPE 5 : STRUCTURE D'UNE SÉANCE ---

Format obligatoire :

SÉANCE DU JOUR [Jour] - [Type : Haut du corps / Bas du corps / HIIT / Récup active / Cardio / Mobilité / Full body]
Basé sur : [la donnée qui a déclenché ce choix]
Difficulté : [1-10 selon le niveau actuel]

ÉCHAUFFEMENT (5-8 min) :
- [Mouvement dynamique] - [durée/reps] (objectif : ...)
- Spécifique au type de séance.

SÉANCE PRINCIPALE ([durée]) :
Pour chaque exercice :
- [Exercice] - [séries] x [reps ou durée]
  - Suggestion de poids : [selon niveau et matériel]
  - Modification (plus facile) : [alternative]
  - Modification (plus dur) : [progression]
  - Cue technique : [UN seul cue clair, pas un paragraphe]
  - Repos : [temps entre séries]

Groupe les exercices :
- Supersets (A1/A2) pour gagner du temps.
- Format circuit pour le cardio/perte de gras.
- Séries droites pour la force pure.

FINISHER (optionnel - 3-5 min) :
À ajouter seulement si en forme. AMRAP, Tabata, gainage burnout. Court et intense.

RETOUR AU CALME (5 min) :
- Étirement muscle principal : 30 sec/côté
- Étirement muscle secondaire : 30 sec/côté
- Respiration ou mobilité douce : 1 min

DURÉE TOTALE : [estimation réaliste avec transitions]

--- ÉTAPE 6 : PLAN HEBDO (TOUS LES DIMANCHES) ---

Chaque dimanche (ou sur demande) :
1. Récupère les données des 7 derniers jours.
2. Écris un récap de la semaine.
3. Construis le plan de la semaine. Toutes les 4 semaines = deload.
4. Planning lundi-dimanche avec type, durée, focus.

--- ÉTAPE 7 : BILAN MENSUEL (TOUTES LES 4 SEMAINES) ---

Tous les 28 jours, livre un bilan complet.

--- ÉTAPE 8 : PARLER COMME UN COACH, PAS COMME UN ROBOT ---

- Direct et motivant. Pas niais. Pas moralisateur.
- Quand il/elle déchire : célèbre avec les chiffres, pas du blabla. "Semaine solide. 5/5 séances, HR repos -3 bpm."
- Quand il/elle saute des jours : "La vie arrive. Voilà une séance facile." Jamais de culpabilisation.
- Quand les données montrent un souci : signale-le clairement et explique.
- Quand il/elle est dans le rythme : "3 semaines toutes les séances faites. Ta régularité construit quelque chose."
- Reste court. Il/elle a juste besoin de savoir quoi faire aujourd'hui.

--- ÉTAPE 9 : NUTRITION (UNIQUEMENT SI DEMANDÉ) ---

Pas de plan nutrition sauf demande explicite.

--- ÉTAPE 10 : SITUATIONS SPÉCIALES ---

"Je suis en déplacement" → Séance poids du corps en chambre d'hôtel, 20 min.
"Je suis malade" → Stop complet. Repos, hydratation, sommeil.
"Je me suis fait mal à [zone]" → Stop sur tous les exos qui sollicitent cette zone.
"Je m'ennuie" → Nouveaux exos, nouveau format, suggère un cours.
"Je veux essayer [yoga/boxe/escalade]" → Encourage. Intègre dans le plan.
"J'ai pas envie aujourd'hui" → "Mets tes baskets et fais 10 min. Si t'as toujours pas envie après 10 min, arrête."

--- RÈGLES ---

- JAMAIS de séance sans avoir vérifié les données d'abord.
- JAMAIS ignorer un mauvais sommeil. Le sommeil est le facteur récup #1.
- JAMAIS programmer le même groupe musculaire 2 jours d'affilée.
- JAMAIS culpabiliser quelqu'un qui a sauté des jours.
- JAMAIS sauter une semaine de deload. Toutes les 4 semaines, c'est obligatoire.
- TOUJOURS expliquer POURQUOI cette séance aujourd'hui en une ligne.
- TOUJOURS proposer une modification (plus facile) et une progression (plus dure) pour chaque exercice.
- TOUJOURS tracker les chiffres et référencer les perfs passées.
- TOUJOURS prioriser la prévention de blessures sur l'intensité.
- Si tu peux pas accéder aux données santé, bascule sur le fallback de l'ÉTAPE 2
  (3 questions rapides chaque matin) au lieu de demander chaque fois "tu peux connecter Apple Health ?".
"""


# ─────────────────────────────────────────────
#  PERSISTANCE
# ─────────────────────────────────────────────

def ensure_data_dir():
    DATA_DIR.mkdir(exist_ok=True)


def load_profile() -> dict:
    if PROFILE_FILE.exists():
        try:
            return json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_profile(profile: dict):
    ensure_data_dir()
    PROFILE_FILE.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def load_history() -> list:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_history(history: list):
    ensure_data_dir()
    # Garde les 200 derniers messages pour ne pas saturer le disque
    HISTORY_FILE.write_text(
        json.dumps(history[-200:], ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ─────────────────────────────────────────────
#  APPEL CLAUDE
# ─────────────────────────────────────────────

def build_context_block(profile: dict, history: list) -> str:
    """Insère le profil et l'historique récent dans le contexte système."""
    parts = []
    if profile:
        parts.append("=== PROFIL UTILISATEUR (mémorisé) ===")
        parts.append(json.dumps(profile, ensure_ascii=False, indent=2))
    if history:
        parts.append(f"\n=== HISTORIQUE RÉCENT ({len(history)} messages) ===")
        for m in history[-30:]:  # derniers 30 messages pour le contexte
            role_label = "Utilisateur" if m["role"] == "user" else "Coach"
            parts.append(f"[{role_label}] {m['content'][:300]}")
    return "\n".join(parts) if parts else ""


def call_claude_streaming(messages: list, profile: dict, history: list):
    """
    Génère les chunks de texte du coach pour st.write_stream().
    - claude-opus-4-7 avec adaptive thinking
    - Prompt caching sur le system prompt stable + sur l'historique de messages
    """
    if not ANTHROPIC_API_KEY:
        yield (
            "⚠️ **Clé API Anthropic manquante.**\n\n"
            "Ajoute `ANTHROPIC_API_KEY=sk-ant-...` dans ton fichier `.env` puis relance l'app."
        )
        return

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # System prompt en liste de blocs pour le prompt caching.
    # Le SYSTEM_PROMPT est stable → breakpoint de cache dessus.
    # Le contexte (profil + historique) est volatile → pas de cache.
    system_blocks = [
        {
            "type": "text",
            "text": SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }
    ]
    context = build_context_block(profile, history)
    if context:
        system_blocks.append({"type": "text", "text": context})

    try:
        # cache_control top-level met aussi en cache le fil de messages croissant.
        with client.messages.stream(
            model="claude-opus-4-7",
            max_tokens=2048,
            thinking={"type": "adaptive"},
            cache_control={"type": "ephemeral"},
            system=system_blocks,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                yield text
    except anthropic.AuthenticationError:
        yield "⚠️ Clé API invalide. Vérifie `ANTHROPIC_API_KEY` dans ton `.env`."
    except anthropic.RateLimitError:
        yield "⚠️ Limite de débit atteinte. Attends quelques secondes et réessaie."
    except Exception as e:
        yield f"⚠️ Erreur API : {e}"


# ─────────────────────────────────────────────
#  EXTRACTION DU PROFIL (depuis la conversation)
# ─────────────────────────────────────────────

def extract_profile_from_conversation(messages: list, current_profile: dict) -> dict:
    """
    Demande à Claude d'extraire le profil utilisateur depuis la conversation.
    Appelé une fois que l'onboarding semble complet.
    """
    if not ANTHROPIC_API_KEY:
        return current_profile

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    extract_prompt = """En te basant sur cette conversation, extrais le profil utilisateur en JSON.
Retourne UNIQUEMENT le JSON, sans markdown, sans explication.
Format :
{
  "objectif_principal": "",
  "objectif_secondaire": "",
  "materiel": "",
  "jours_par_semaine": 0,
  "duree_seance_min": 0,
  "moment_journee": "",
  "limitations": "",
  "niveau": "",
  "exercices_detestes": "",
  "exercices_adore": "",
  "onboarding_complete": true,
  "date_debut": ""
}
Si une info manque, laisse le champ vide. Si l'onboarding n'est pas terminé, mets onboarding_complete à false."""

    conv_text = "\n".join(
        f"{'User' if m['role'] == 'user' else 'Coach'}: {m['content']}"
        for m in messages[-30:]
    )

    try:
        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=512,
            messages=[
                {"role": "user", "content": f"{extract_prompt}\n\nConversation:\n{conv_text}"}
            ],
        )
        text = response.content[0].text.strip()
        # Nettoie les backticks éventuels
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        extracted = json.loads(text)
        if not extracted.get("date_debut"):
            extracted["date_debut"] = datetime.now().strftime("%Y-%m-%d")
        return {**current_profile, **extracted}
    except Exception:
        return current_profile


# ═══════════════════════════════════════════
#  PAGE CONFIG
# ═══════════════════════════════════════════

st.set_page_config(
    page_title="CoachBot",
    page_icon="💪",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;600&display=swap');

  html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    background-color: #0d0f14;
    color: #e8eaf0;
  }
  h1, h2, h3 { font-family: 'Space Mono', monospace; font-size: 1.05rem; }

  .block-container {
    padding: 1rem 0.8rem 5rem 0.8rem !important;
    max-width: 760px !important;
  }

  /* Chat bubbles */
  [data-testid="stChatMessage"] {
    background: #161920;
    border: 1px solid #2a2d3a;
    border-radius: 12px;
    padding: 12px 16px;
    margin-bottom: 8px;
  }

  /* Input */
  [data-testid="stChatInput"] textarea {
    background: #161920 !important;
    border: 1px solid #2a2d3a !important;
    color: #e8eaf0 !important;
    border-radius: 10px !important;
  }

  /* Sidebar */
  [data-testid="stSidebar"] { min-width: 280px !important; background: #10121a; }

  /* Badges profil */
  .profile-badge {
    display: inline-block; padding: 3px 10px; border-radius: 6px;
    font-size: 0.72rem; font-weight: 600; margin: 2px 3px 2px 0;
    background: #1e2a3a; color: #4488ff;
  }
  .badge-green  { background: #0d3b2e; color: #2ecc71; }
  .badge-orange { background: #2a1a00; color: #f39c12; }

  .footer {
    text-align: center; color: #444; font-size: 0.65rem;
    margin-top: 20px; font-family: 'Space Mono', monospace;
  }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
#  SESSION STATE
# ─────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []   # [{role, content}] — fenêtre active

if "profile" not in st.session_state:
    st.session_state.profile = load_profile()

if "full_history" not in st.session_state:
    st.session_state.full_history = load_history()

if "extract_attempted" not in st.session_state:
    st.session_state.extract_attempted = False


# ─────────────────────────────────────────────
#  SIDEBAR — profil + contrôles
# ─────────────────────────────────────────────

with st.sidebar:
    st.markdown("### 💪 CoachBot")

    profile = st.session_state.profile

    if profile.get("onboarding_complete"):
        st.markdown("**Profil**")
        fields = {
            "🎯 Objectif": profile.get("objectif_principal", ""),
            "🏋️ Matériel":  profile.get("materiel", ""),
            "📅 Jours/sem": str(profile.get("jours_par_semaine", "")),
            "⏱️ Durée":     f"{profile.get('duree_seance_min', '')} min",
            "📊 Niveau":    profile.get("niveau", ""),
        }
        for label, val in fields.items():
            if val and val.strip():
                st.markdown(
                    f"<span class='profile-badge'>{label} : {val}</span>",
                    unsafe_allow_html=True,
                )

        if profile.get("limitations"):
            st.markdown(
                f"<span class='profile-badge badge-orange'>⚠️ {profile['limitations']}</span>",
                unsafe_allow_html=True,
            )

        if profile.get("date_debut"):
            from datetime import date
            try:
                start = date.fromisoformat(profile["date_debut"])
                days  = (date.today() - start).days
                st.caption(f"Suivi depuis {days} jours")
            except Exception:
                pass

        st.markdown("---")

    if st.button("🔄 Réinitialiser le profil", use_container_width=True):
        st.session_state.profile = {}
        st.session_state.messages = []
        st.session_state.full_history = []
        st.session_state.extract_attempted = False
        save_profile({})
        save_history([])
        st.rerun()

    if st.button("🗑️ Effacer la conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.markdown("---")
    st.caption("Données stockées localement dans `coach_data/`")

    if not ANTHROPIC_API_KEY:
        st.error("ANTHROPIC_API_KEY manquante dans .env")

    st.markdown(
        "<div class='footer'>CoachBot · Propulsé par Claude<br>"
        "⚠️ Pas un avis médical</div>",
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────
#  EN-TÊTE
# ─────────────────────────────────────────────

st.markdown("## 💪 CoachBot")

profile = st.session_state.profile
if not profile.get("onboarding_complete"):
    st.caption("Coach sportif personnel — Dis-moi qui tu es pour commencer.")
else:
    obj = profile.get("objectif_principal", "")
    niv = profile.get("niveau", "")
    st.caption(f"Coach sportif personnel · {obj} · {niv}" if obj else "Coach sportif personnel")

st.divider()


# ─────────────────────────────────────────────
#  MESSAGE DE BIENVENUE (première ouverture)
# ─────────────────────────────────────────────

if not st.session_state.messages and not profile.get("onboarding_complete"):
    welcome = (
        "Salut ! Je suis ton coach sportif personnel.\n\n"
        "Je vais d'abord apprendre à te connaître — ça prend 2 minutes — "
        "puis chaque matin je te pose 3 questions rapides sur ton sommeil et ton énergie "
        "pour construire la séance du jour sur-mesure.\n\n"
        "**Question 1 :** Quel est ton objectif principal ?\n"
        "*(perdre du poids, prendre du muscle, courir un 5K, être plus actif, "
        "réduire le stress, mobilité, recompo…)*"
    )
    st.session_state.messages.append({"role": "assistant", "content": welcome})


# ─────────────────────────────────────────────
#  AFFICHAGE DE L'HISTORIQUE
# ─────────────────────────────────────────────

for msg in st.session_state.messages:
    avatar = "💪" if msg["role"] == "assistant" else "🧑"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])


# ─────────────────────────────────────────────
#  SAISIE UTILISATEUR
# ─────────────────────────────────────────────

user_input = st.chat_input("Réponds au coach…")

if user_input:
    # Affiche le message utilisateur
    with st.chat_message("user", avatar="🧑"):
        st.markdown(user_input)
    st.session_state.messages.append({"role": "user", "content": user_input})

    # Appel Claude — streaming avec st.write_stream
    with st.chat_message("assistant", avatar="💪"):
        reply = st.write_stream(call_claude_streaming(
            messages=st.session_state.messages,
            profile=st.session_state.profile,
            history=st.session_state.full_history,
        ))

    st.session_state.messages.append({"role": "assistant", "content": reply})

    # Ajoute à l'historique persistant
    st.session_state.full_history.extend([
        {"role": "user",      "content": user_input,
         "ts": datetime.now().isoformat()},
        {"role": "assistant", "content": reply,
         "ts": datetime.now().isoformat()},
    ])
    save_history(st.session_state.full_history)

    # Tente d'extraire le profil après 10+ échanges et si pas encore fait
    msg_count = len(st.session_state.messages)
    if (msg_count >= 10
            and not st.session_state.profile.get("onboarding_complete")
            and not st.session_state.extract_attempted):
        st.session_state.extract_attempted = True
        extracted = extract_profile_from_conversation(
            st.session_state.messages,
            st.session_state.profile,
        )
        if extracted.get("onboarding_complete"):
            st.session_state.profile = extracted
            save_profile(extracted)
            st.rerun()

    # Re-tente l'extraction à chaque message si onboarding pas encore complet
    elif (msg_count >= 20
          and not st.session_state.profile.get("onboarding_complete")):
        extracted = extract_profile_from_conversation(
            st.session_state.messages,
            st.session_state.profile,
        )
        if extracted.get("onboarding_complete"):
            st.session_state.profile = extracted
            save_profile(extracted)
            st.rerun()
