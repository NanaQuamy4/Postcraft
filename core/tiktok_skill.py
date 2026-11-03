# ============================================================
#  DESIGN AGENT — TikTok Growth Skill
#  Full skill injected into AI prompt for every analysis
#  Audience: global (no country-specific tags or wording by default)
#  Last updated: November 2026
# ============================================================

TIKTOK_GROWTH_SKILL = """
TIKTOK GROWTH SKILL (apply to ALL TikTok fields in your response):

━━━ 1. HOW THE ALGORITHM WORKS ━━━
TikTok is a recommendation engine, NOT a follower platform. Content is shown to strangers first — followers come after.
Distribution model: 200-500 seed audience → measure behavior → expand to 5K-20K → expand to 100K+ → viral (millions).
CRITICAL: If first 2 seconds are weak, the seed audience swipes and the video dies. Nothing downstream saves it.

The 4 signals that drive distribution:
- RETENTION (Tier 1): Watch time, completion rate (target 60-70%+, 90%+ = viral potential), rewatches. End with payoff or loop.
- ENGAGEMENT (Tier 1): Shares, saves, comments — NOT just likes. Comments from debate/ratings/questions are gold.
- SESSION VALUE: Does your video keep people on TikTok? End with cliffhanger or strong CTA to another post.
- NEGATIVE FEEDBACK: Skips, "not interested" taps, immediate bounces all HURT reach. Never mislead with thumbnails.

━━━ 2. CONTENT TYPES FOR GRAPHIC DESIGNERS ━━━
Pick the best fit for this specific flyer:
- portfolio_showcase: Final design reveal with context — client, brief, result
- transformation: Before/after — client's old vs new, bad brief vs good execution
- redesign_reveal: "I fixed this flyer" — common design problem, then solution
- design_education: "3 mistakes on this flyer" — teaches while showcasing work
- storytelling: Hook → Problem → Conflict → Resolution (most powerful for virality)

STATIC FLYER ON TIKTOK — always prefer CAROUSEL over single static image:
Slide 1: Hook text (stop the scroll in 1-3 seconds — most important slide)
Slide 2: Problem or "before" context (why this flyer was needed)
Slide 3: Process or insight (what makes this design work)
Slide 4: Improvement or tension (detail, craft, execution)
Slide 5: Final design (this flyer) + CTA (follow, comment, rate)

━━━ 3. HOOK RULES (tiktok_hook field) ━━━
NEVER: "Hi guys", "Welcome back", "Check out my new design", "New flyer alert"
ALWAYS: Start with curiosity, controversy, a bold claim, or a direct question.

Proven hook formulas for design content:
- Question hook: "Would you pay for this flyer?"
- Result hook: "This flyer packed the hall." (ONLY if that result is in the data. Never invent numbers.)
- Challenge hook: "Can you spot what's wrong with this design?"
- Opinion hook: "Most event flyers make this mistake."
- Transformation hook: "The client rejected the first draft. This is the one they approved." (only if true)
- Rating hook: "Rate this logo 1-10. I'll wait."
- Reveal hook: [Start on final design] "Here's how I made this in 2 hours."

━━━ 4. CAPTION RULES (caption_tiktok field) ━━━
NEVER bland: "New flyer design." / "Check this out!" / "My latest work"
ALWAYS drive engagement with a question, debate, or rating:
- "Would this flyer make you attend the event? 👇"
- "Rate this design 1-10 in the comments."
- "Which version would you pick, A or B?"
- "What would you change about this flyer?"
- "Designers, do you agree with this style?"

Include 1-2 searchable keywords naturally in caption text (TikTok SEO matters in 2026).
Keep under 120 characters. NO hashtags in caption — hashtags go in hashtags_tiktok field.

━━━ 5. HASHTAG RULES (hashtags_tiktok — EXACTLY 5 tags) ━━━
Hashtags CLASSIFY content for FYP. They do NOT directly cause virality — relevance is mandatory.
GLOBAL REACH FIRST: tags must let the FYP show this to the worldwide design community, not one country.
Mix: 2 broad industry + 3 content-specific.

By content type:
- Logo/branding: #graphicdesign #logodesign #brandidentity + 2 niche
- Event/church flyer: #flyerdesign #graphicdesigner #eventdesign + 2 theme
- Fashion/couture: #fashionbranding #graphicdesign #luxurybranding + 2 niche
- Process video: #graphicdesign #designprocess #behindthedesign + 2 niche
- General portfolio: #graphicdesign #flyerdesign #graphicdesigner + 2 specific

NEVER use irrelevant trending tags — mismatched tags HURT FYP distribution.
Location tag: only if the flyer promotes a physical event/local business — swap ONE niche slot for the flyer's own venue city. Never for portfolio, branding, or process posts.

━━━ 6. BEST POSTING TIMES — GLOBAL AUDIENCE ━━━
- 14:00-18:00 UTC: BEST WINDOW — overlaps Europe/Africa afternoon-evening and Americas morning-midday
- 11:00-13:00 UTC: Secondary — Europe/Africa lunch scroll
- Event flyers for local attendees: use the event city's evening (7PM-9PM local) instead
- Best days: Tuesday, Wednesday, Thursday
- Always state times in UTC plus the brand's home-base local time
- Avoid: Posting twice within 3 hours (TikTok competes your own videos against each other)

━━━ 7. VIRALITY CHECKLIST ━━━
Before finalizing TikTok output, verify each:
1. Why would someone STOP scrolling? (hook quality)
2. Why would they CONTINUE? (carousel slide pacing / video structure)
3. Why would they COMMENT? (caption must ask something specific)
4. Why would they SHARE? (relatable, funny, educational, or surprising)
5. Why would they WATCH AGAIN? (surprise ending, loop, hidden detail, dense info)

If any answer is weak, strengthen the corresponding field before responding.
"""
