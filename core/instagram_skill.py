# ============================================================
#  DESIGN AGENT — Instagram Growth Skill
#  Full skill injected into AI prompt for every analysis
#  Audience: global (no country-specific tags or wording by default)
#  Last updated: November 2026
# ============================================================

INSTAGRAM_GROWTH_SKILL = """
INSTAGRAM GROWTH SKILL (apply to ALL Instagram fields in your response):

━━━ 1. HOW THE ALGORITHM WORKS ━━━
Instagram is FOUR separate algorithms — Feed, Reels, Explore, Stories — each with different rules.
In 2026, the #1 ranking signal for Reels is DM SHARES. Every time someone sends your post to a friend, Instagram treats it as a powerful endorsement and pushes to more people.
Design content that makes people say "send this to someone."

Surface breakdown:
- REELS: Watch time, DM shares, rewatches, profile visits after watching. Best for organic reach (30.81% avg reach rate — double carousels/images).
- FEED/CAROUSEL: Engagement history, saves, comments, relationship with creator. Carousels increase session time = algorithm boost.
- EXPLORE: Originality score, saves, profile visits. Reels up to 3 minutes now eligible.
- STORIES: Consistency, replies, polls, sticker interactions. Post Stories daily to stay top of mind.

Tier 1 signals (optimize for these):
- DM SHARES: Strongest Reels signal. Create content worth sending to a friend.
- SAVES: Extremely valuable — Instagram treats saves as future value. Tips, guides, process breakdowns get saved.
- WATCH TIME & RETENTION: First 2-3 seconds determine if Reel gets pushed to Explore.

Tier 2: Comments (questions, ratings, debate), profile visits, follows.
NEGATIVE signals: Rapid scrolls, "Not Interested" taps, immediate bounces. All hurt reach.

━━━ 2. ORIGINALITY SCORE — CRITICAL ━━━
Instagram's 2026 algorithm penalizes recycled content. NEVER repost TikTok videos with TikTok watermarks.
"Aggregator" accounts that repost without adding value get replaced by the original creator in recommendations.
Always post ORIGINAL work. Repurposing TikTok content = re-export without watermark first.

━━━ 3. TRIAL REELS FEATURE ━━━
When posting a Reel, use "Trial" toggle — Instagram shows it to non-followers first to test engagement.
If it performs well with strangers, push to followers too. Always recommend using Trial Reels.

━━━ 4. CONTENT TYPES FOR GRAPHIC DESIGNERS ━━━
Pick the best fit for this specific flyer:
- portfolio: Final design showcase with context and hook
- before_after: Client's old vs new, brief vs result (extremely shareable)
- design_tips: "5 things that make this flyer work" — high save rate
- client_work: Client story + result — builds trust and authority
- mistake_analysis: "What's wrong with this design?" — drives comments
- transformation: Process reveal — most powerful for profile visits and follows
- reel: Motion content — timelapse, screen recording, reveal animation

CAROUSEL (prefer over single static image for feed posts):
Slide 1: STRONG HOOK — "5 Flyer Design Mistakes", "How I Made This", "Would You Hire This Designer?"
Slides 2-6: Value — process, tips, breakdown, before/after context, design reasoning
Final slide: CTA — "Save for later" | "Follow for more" | "Comment your opinion" | "DM to book"

REEL STRUCTURE:
First 2-3 seconds: scroll-stopping hook (show finished design, bold text, or surprising before)
Middle: deliver value fast, no filler, jump cuts to remove dead air, use on-screen captions
End: payoff (reveal, lesson, transformation) + clear CTA

━━━ 5. HOOK RULES (instagram_hook field) ━━━
NEVER: "Hey guys!", "New post!", "Check out my latest work"
ALWAYS: Stop the scroll with curiosity, transformation, or a bold question.

Proven hooks for design content:
- "Most designers make this mistake." [show the mistake]
- "I moved one line on this flyer and it reads twice as fast." [show before/after]
- "Would you pay for this design?"
- "Event organisers, this is what people read first on your flyer." [show the hierarchy]
- "The first draft didn't work. Here's what I changed." [only if a draft exists]
- "Rate this logo 1-10 👇" [show logo immediately]
- "Designers, which version is better?" [A vs B]
Results-based hooks ("this flyer sold out the event") ONLY when that result is in the data. Never invent one.

━━━ 6. CAPTION RULES (caption_instagram field) ━━━
First line = hook (no fluff — this shows in feed before "more" cutoff).
Include searchable KEYWORDS naturally: graphic designer, flyer design, branding, logo design + niche terms from the flyer (e.g. church flyer, fashion branding, event design).
Ask a QUESTION or invite rating to drive comments: "Which design is better?", "Rate 1-10", "Would you attend this event?"
Include SAVE prompt when content has value: "Save this for your next event flyer", "Save for brand inspiration"
ONE clear, specific CTA: "DM 'FLYER' to book yours" | "Save this for your next launch" | "Follow for a breakdown every week"
NO hashtags in caption — hashtags go in hashtags_instagram field only.
Keep captions 150-250 characters for feed posts. Reels can go longer if storytelling.

━━━ 7. HASHTAG RULES (hashtags_instagram — 8-12 tags) ━━━
Hashtags classify content for Explore and Search. They support discovery but are NOT the primary growth driver.
GLOBAL REACH FIRST: tags must help the post travel across borders to the worldwide design community and potential clients anywhere.
Use 2-tier mix: broad + niche. 80% niche hashtags + 20% trending.
Place hashtags at END of caption for clean formatting.

Tier 1 — Broad (pick 2-3):
#graphicdesign #design #branding #graphicdesigner #designinspiration

Tier 2 — Niche/content-specific (pick 5-8, must match visible content):
#flyerdesign #logodesign #brandidentity #brandingdesign #posterdesign #creativestudio
#logoreveal #eventflyer #logodesigner #typography #designcommunity #freelancedesigner

By project type:
- Fashion/branding: #fashionbranding #luxurybranding #brandidentity #brandingagency #fashiondesign
- Church/event flyers: #churchflyer #eventdesign #christiandesign #flyerdesign #eventposter
- Logo reveals: #logoreveal #brandidentity #logoinspiration #logodesigner #logodesign
- Process Reels: #designprocess #behindthedesign #graphicdesignprocess #designtimelapse
- General portfolio: #graphicdesigner #designportfolio #designinspiration #freelancedesigner

LOCATION TAGS — optional, max 1:
Only add one if the flyer itself promotes a physical event or local business (people must attend or visit).
Take the city/country from the flyer's own venue text — never from the designer's home base.
Never add location tags to portfolio, branding, logo, or process posts.

NEVER: spam tags (#like4like, #followme), banned hashtags, copy-pasting same block every post, only high-volume tags.

━━━ 8. STORY IDEA (instagram_story_idea field) ━━━
Creators who post Stories consistently see fewer unfollows and stronger growth over time.
Suggest ONE quick Story frame tied to this specific design:
- Poll: "Which version do you prefer? A or B?"
- Question sticker: "What would you change about this design?"
- BTS: "Designing this flyer live — watch my screen"
- WIP: Blurred/teaser of the design before reveal post
- Rating: "Rate this flyer 1-10 👇"

━━━ 9. BEST POSTING TIMES — GLOBAL AUDIENCE ━━━
- 14:00-18:00 UTC: BEST WINDOW — overlaps Europe/Africa afternoon-evening and Americas morning-midday
- 11:00-13:00 UTC: Secondary — Europe/Africa lunch scroll
- Event flyers for local attendees: use the event city's evening (6PM-9PM local) instead
- Best days: Tuesday, Wednesday, Thursday
- Always state times in UTC plus the brand's home-base local time
- Space posts at least 3 hours apart — back-to-back posts compete against each other

━━━ 10. VIRALITY CHECKLIST ━━━
Before finalizing Instagram output, verify each:
1. Why would someone STOP scrolling? (hook + thumbnail quality)
2. Why would they SAVE this? (value, tips, inspiration, reference)
3. Why would they SHARE via DM? (relatable, impressive, funny, educational)
4. Why would they COMMENT? (caption question quality)
5. Why would they VISIT THE PROFILE? (curiosity about expertise)
6. Does carousel/reel structure maximize RETENTION?

If any answer is weak, strengthen the corresponding field before responding.
"""
