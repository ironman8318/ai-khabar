"""Picks the news that matters to each kind of reader, with one thing to do about it.

Each story gets one topic. WEIGHT says how much a reader cares about that topic (0 = never show it).
ADVICE holds the "why it matters" and "what to do" lines. They are general tips written for the topic,
not claims about the story itself, so keep them true for any story on that topic.
"""
import math
import re

READERS = {"student": "I'm a student", "tech": "I work in tech", "office": "I have a non-tech job"}

# topic: (label, keywords). A headline match counts 3, a snippet match 1. Earlier topics win ties.
TOPICS = {
    "jobs": ("Jobs", r"jobs|hiring|recruit(?:ment|ing|ers?)|careers?|lay(?:s|ing)? ?offs?|laid off|freshers?|salar(?:y|ies)|"
                     r"workforce|headcount|job market|upskill\w*|skills gap|interns?(?:hips?)?|placements?"),
    "study": ("Studying", r"students?|colleges?|universit(?:y|ies)|schools?|courses?|exams?|education|teachers?|"
                          r"homework|classrooms?|tuition|scholarships?"),
    "security": ("Staying safe", r"cyber\w*|hack\w*|scams?|fraud|deepfakes?|breach\w*|malware|phishing|"
                                 r"privacy|passwords?|surveillance"),
    "coding": ("Coding", r"coding|code|codex|cursor|claude code|vs code|sdk|programming|"
                         r"software engineers?|github|vibe coding"),
    "models": ("New models", r"new (?:ai )?models?|gpt[- ]?\w*\d[\w.]*|gpt-ada|opus|sonnet|gemini \d[\w.]*|llama|qwen\d*|"
                             r"mistral \d|open[- ]weights?|llms?|ai models?"),
    "apps": ("Everyday AI", r"apps?|chatgpt|assistants?|voice|video|images?|photos?|translat\w+|dictation|shopping|"
                            r"whatsapp|browser|smart speaker|workflow|productivity|chatbots?"),
    "policy": ("Rules and rights", r"laws?|lawmakers?|regulat\w+|senate|parliament|courts?|lawsuit|sues?|sued|copyright|"
                                   r"bans?|banned|governments?|export controls?|guardrails?|policy|safety"),
    "health": ("Science and health", r"doctors?|health\w*|medic\w+|patients?|scientists?|physic\w+|biolog\w+|"
                                     r"stud(?:y|ies)|research(?:ers?)?"),
    "chips": ("Chips and power", r"chips?|chipmakers?|gpus?|semiconductors?|data ?cent(?:er|re)s?|supercomputer|power grid"),
    "robots": ("Robots", r"robots?|robotics?|humanoids?|drones?|self-driving|robotaxis?"),
    "money": ("Business", r"raises?|funding|valuation|acquires?|acquisition|ipo|revenue|invest\w*|startups?|deals?|"
                          r"\$[\d.]+ ?(?:m|b|million|billion)\b|₹ ?[\d.,]+ ?(?:cr|crore|lakh)"),
}
MATCH = {t: re.compile(rf"(?<!\w)(?:{rx})(?!\w)", re.I) for t, (_, rx) in TOPICS.items()}

# Never put a cheerful tip next to these.
SENSITIVE = re.compile(r"suicid|self-harm|murder|killed|dead|deaths?|dies|died|abus|assault|rape|terror|csam", re.I)

WEIGHT = {
    "student": dict(jobs=5, study=5, apps=4, coding=3, models=3, health=3, security=2, robots=2, policy=1, chips=1, money=1),
    "tech": dict(coding=5, models=5, jobs=4, security=4, chips=3, policy=2, health=1, robots=2, money=2, apps=2, study=0),
    "office": dict(apps=5, jobs=5, security=4, policy=3, money=3, models=2, health=2, robots=1, chips=1, study=1, coding=0),
}

# (why it matters, what to do)
ADVICE = {
    "student": {
        "jobs": ("Hiring changes decide which skills get you your first job.",
                 "Pick one AI skill that job ads keep asking for, and build a small project with it."),
        "study": ("Colleges are still working out what AI use is allowed.",
                  "Check your college's AI rules before your next assignment."),
        "apps": ("Free tools change quickly, and the right one saves study hours.",
                 "If you can use it, try it on a topic you already know, so you can spot its mistakes."),
        "coding": ("AI now writes a lot of routine code, so understanding it counts for more.",
                   "Build something small with an AI tool, then explain every line yourself."),
        "models": ("Newer models can explain harder topics, but they still make things up.",
                   "If you can use it, ask a question from your syllabus and check the answer in your book."),
        "health": ("Research news can point you to project and higher-study ideas.",
                   "Look up the original paper or lab. It may give you your next project idea."),
        "security": ("Students are common targets for fake job and scholarship messages.",
                     "Turn on two-step login for your email today."),
        "robots": ("Robotics needs mechanical, electronics and software skills together.",
                   "Look for a robotics club or a free simulator to practise on."),
        "policy": ("New rules shape which AI tools and careers grow next.",
                   "Read the full story once. It is useful for interviews and group discussions."),
        "chips": ("Chip and data-centre projects create engineering jobs.",
                  "If you study electronics or electrical, look up a beginner chip-design course."),
        "money": ("Funded startups are often the ones that hire interns.",
                  "Look at the careers pages of companies in this field for internships."),
    },
    "tech": {
        "coding": ("Your team's tools and review habits may need to change.",
                   "If your team can use it, test it on one low-risk task and measure the time saved."),
        "models": ("A model change can alter your quality, cost and speed.",
                   "Run it on your own test cases before switching, and compare the price."),
        "jobs": ("Cuts and hiring show which skills companies still pay for.",
                 "Update your resume with one AI project and its measured result."),
        "security": ("Attackers use the same AI tools that you do.",
                     "Check what your AI tools and agents can access, and remove what they don't need."),
        "chips": ("Chip supply affects cloud prices and what you can run.",
                  "Review your GPU or inference bill before you plan the next quarter."),
        "policy": ("Rules can limit which models and data you may use.",
                   "Ask your legal or security team if this affects a tool you rely on."),
        "money": ("Funding shows where demand, and hiring, is heading.",
                  "Note the problem this company solves and whether your product competes."),
        "apps": ("User habits set in consumer apps soon become product requests.",
                 "Try the feature once and note what your users might ask for."),
        "robots": ("Robotics is opening up to software engineers.",
                   "Try a free robot simulator if you want to move into this field."),
        "health": ("Today's research often becomes next year's product feature.",
                   "Look up the original paper and check whether its code is available."),
    },
    "office": {
        "apps": ("Small AI features can remove routine work from your day.",
                 "If you can use it, try it on one weekly task and check the result before you send it."),
        "jobs": ("Routine tasks are changing first, in every department.",
                 "List your three most repetitive tasks and learn to do one with AI."),
        "security": ("Fake voices, emails and invoices are getting harder to spot.",
                     "Confirm any urgent payment request by calling a number you already have."),
        "policy": ("Company rules on AI usually follow new laws.",
                   "Ask which AI tools your company allows before you paste in any work data."),
        "money": ("Where money goes shows which industries will change next.",
                  "Ask yourself whether your company buys from, or competes with, firms like this."),
        "models": ("You don't need the technical details, only whether your tools get better.",
                   "If you can use it, give it one real task, such as a summary, and compare it with your own."),
        "health": ("AI is entering hospitals, labs and insurance.",
                   "Treat AI health answers as a starting point and ask a doctor before acting."),
        "study": ("Short courses can now cover practical AI skills for any job.",
                  "Ask HR whether your company pays for a beginner AI course."),
        "robots": ("Factories, warehouses and delivery will feel this first.",
                   "If you work in operations, ask what is being automated and who will run it."),
        "chips": ("Chip demand affects device prices and power use.",
                  "Compare prices before you plan any big device purchase."),
    },
}


def topic_of(title, text):
    scores = {t: 3 * len({m.lower() for m in rx.findall(title)}) + len({m.lower() for m in rx.findall(text)})
              for t, rx in MATCH.items()}
    best = max(TOPICS, key=lambda t: scores[t])  # max keeps the first on a tie
    return best if scores[best] >= 3 else None  # needs at least one headline match


def pick_for_readers(stories, official, now, count=5):
    """Five stories per reader, each on a different topic, so the advice never repeats."""
    pool = []
    for s in stories:
        age = (now - s["time"]) / 3600
        # Company blogs sell their own products, so only newsrooms are picked. Layoffs stay useful for longer.
        if s["source"] in official or s["source"] == "arXiv" or age > (24 * 14 if "layoffs" in s["cats"] else 72):
            continue
        topic = None if SENSITIVE.search(s["title"] + " " + s["snippet"]) else topic_of(s["title"], s["snippet"])
        if topic:
            newsrooms = 1 + sum(a["source"] not in official for a in s["also"])
            pool.append((topic, math.log2(1 + newsrooms) - age / 48, s))
    out = {}
    for reader, weight in WEIGHT.items():
        picks, topics = [], set()
        for topic, value, s in sorted(pool, key=lambda p: -(weight[p[0]] + p[1])):
            if weight[topic] and topic not in topics:
                topics.add(topic)
                why, do = ADVICE[reader][topic]
                picks.append({k: s[k] for k in ("title", "url", "source", "time")} |
                             {"topic": TOPICS[topic][0], "why": why, "do": do})
            if len(picks) == count:
                break
        out[reader] = {"label": READERS[reader], "picks": picks}
    return out
