# ============================================================
#  DESIGN AGENT — Caption Copy Rules
#  Condensed from the copywriting, humanizer and
#  marketing-psychology skills. Injected into every caption prompt
#  so posts read like a person wrote them and give people a reason to act.
# ============================================================

import re

COPY_RULES_SKILL = """
CAPTION COPY RULES (apply to EVERY caption, hook, slide text and story idea):

━━━ 1. WRITE FROM THE FLYER'S FACTS ━━━
Every caption must contain at least one detail that is only true of THIS design:
the event name, the client's industry, a colour or type choice, the date, the problem the design solves.
Swap test: if the caption would work unchanged under another designer's post, rewrite it.
Name the outcome for the client (people showing up, a brand looking premium, a menu that sells),
then the design choice that delivers it. Outcome first, technique second.

━━━ 2. NEVER INVENT PROOF ━━━
Do NOT make up numbers, results, testimonials, client quotes or attendance figures
("increased sales by 40%", "the client loved it"). Only use results that appear on the flyer
or in the data you were given. Without proof, describe the design decision and the intent behind it.

━━━ 3. BANNED AI PATTERNS (readers scroll past copy that sounds generated) ━━━
- Contrast reveals: "It's not just a flyer, it's a statement." / "Not X. Y." State the point directly.
- Negation lists: "No clutter. No confusion. Just results." Say what IS there.
- Self-answered questions: "The result? A flyer that pops." Just say it.
- Colon reveals: "The secret: hierarchy." Write a normal sentence.
- Stock openers: "Introducing...", "Say goodbye to...", "Elevate your brand", "Unlock", "Take it to the next level",
  "In today's world", "Whether you're X or Y", "Here's the thing", "Let's dive in".
- Fake-profound closers: "Because your brand deserves it." "And that changes everything."
- Empty words: elevate, seamless, stunning, vibrant, captivating, showcase, testament, journey, game-changer,
  next-level, unleash, delve, meticulous, robust. Replace each with the fact it stands in for.
- Em dashes (—) and en dashes (–): never use them in captions, hooks or slide text. Use a period or comma.
- Fragment drumbeats ("Bold. Clean. Iconic.") and reflexive lists of three. Use as many items as the facts support.

━━━ 4. SOUND LIKE A PERSON ━━━
- Simple words: "use" not "utilize", "made" not "crafted".
- Vary sentence length. One short sentence next to a longer one.
- Active voice, with a person as the subject: "I set the date in gold so it's the first thing you read."
- Max ONE exclamation mark per caption. Max 2 emojis, never as bullet points.
- Sentence case, no ALL-CAPS words, no unicode bold letters.

━━━ 5. PERSUASION PRINCIPLES (use honestly) ━━━
- Curiosity gap (Zeigarnik): open a loop in the hook that the carousel or caption closes
  ("The first draft had the date at the bottom. Swipe to see why that changed.").
- Reciprocity: give one useful design insight in the caption. Generous captions get saved and followed.
- Social proof: mention the client or event type only when real. Never fake popularity.
- Unity: speak to the shared identity of designers and business owners anywhere ("If you run events, ...").
- Loss aversion and urgency: ONLY when the flyer has a real date or deadline. Never fake scarcity.
- Contrast effect: before/after or draft/final framing makes the improvement easy to see.
- Jobs to be done: a business owner doesn't want a flyer. They want people at the event. Write to that job.
- Pratfall: an honest note about a hard choice or a rejected draft builds more trust than claiming perfection.

━━━ 6. CTAs: ONE CLEAR NEXT STEP ━━━
Pick ONE primary action per caption (Hick's law). Make it specific:
weak "DM me" / "Link in bio", strong "DM 'FLYER' for your event's design" or "Save this for your next launch".
Comment prompts must be easy to answer in one word or number ("A or B?", "Rate it 1-10").

━━━ 7. SELF-CHECK BEFORE RETURNING JSON ━━━
Re-read each caption and hook. Remove any dash, banned pattern or invented fact.
Confirm each caption names something specific to this design and ends with one clear action.
"""


# Models don't follow formatting rules every time, so enforce the mechanical ones in code.
_CAPTION_KEY_WORDS = ("caption", "hook", "carousel", "story_idea", "intro_text")


def _clean_text(text):
    text = text.replace("\u2011", "-").replace("\u202f", " ").replace("\u00a0", " ")
    text = re.sub(r"\s*[\u2014\u2013]\s*|\s+--\s+", ", ", text)   # em/en dashes
    text = re.sub(r"(?<!\w)#\w+", "", text)                       # hashtags belong in hashtag fields
    text = re.sub(r",\s*([,.?!])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def clean_caption_fields(result):
    """Strip dashes and stray hashtags from caption/hook fields of an AI result dict."""
    if not isinstance(result, dict):
        return result
    for key, value in result.items():
        if not any(word in key for word in _CAPTION_KEY_WORDS):
            continue
        if isinstance(value, str):
            result[key] = _clean_text(value)
        elif isinstance(value, list):
            result[key] = [_clean_text(v) if isinstance(v, str) else v for v in value]
    return result
