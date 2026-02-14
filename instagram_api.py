from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Optional, Dict
import os

app = FastAPI(title="Instagram Clippers Profile Scorer")

# ---------- Pydantic Models ----------
class InstagramProfileInput(BaseModel):
    username: str
    followersCount: int
    followsCount: int
    biography: str
    isBusinessAccount: bool
    businessCategoryName: Optional[str] = ""
    isVerified: bool
    private: bool
    profilePicUrl: Optional[str] = None
    externalUrls: Optional[List[str]] = None
    postsCount: Optional[int] = 0
    highlightReelCount: Optional[int] = 0

class ApifyInput(BaseModel):
    profiles: List[InstagramProfileInput]
    country_filter: Optional[str] = None  # NEW (optional region filter)

class ScoreBreakdown(BaseModel):
    follower_score: int
    keyword_score: int
    business_bonus: int
    verified_bonus: int
    activity_score: int
    engagement_score: int

class TopProfileOutput(BaseModel):
    username: str
    followers: int
    score: int
    rank: int
    businessCategory: str
    verified: bool
    reason: ScoreBreakdown

class RejectedProfile(BaseModel):
    username: str
    reason: str

class FinalOutput(BaseModel):
    total_profiles_received: int
    total_profiles_after_filter: int
    top_20: List[TopProfileOutput]
    rejected_profiles: List[RejectedProfile]

# ---------- Configuration ----------
MIN_FOLLOWERS = 1000
MAX_FOLLOWERS = 500_000

SPAM_KEYWORDS = ["earn money", "crypto", "trading", "dm for promotion"]

FILTER_KEYWORDS = ["barber", "fade", "haircut", "clippers", "grooming", "stylist"]

SCORE_KEYWORDS = [
    "barber", "fade", "haircut", "clipper",
    "clippers", "grooming", "stylist",
    "academy", "training"
]

# ---------- Helpers ----------
def contains_any(text: str, keywords: List[str]) -> bool:
    text = (text or "").lower()
    return any(k in text for k in keywords)

def count_matches(text: str, keywords: List[str]) -> int:
    text = (text or "").lower()
    return sum(1 for k in keywords if k in text)

def filter_profile(profile: InstagramProfileInput, country_filter: Optional[str]):
    if profile.private:
        return False, "Private account"

    if profile.followersCount < MIN_FOLLOWERS:
        return False, "Too few followers"

    if profile.followersCount > MAX_FOLLOWERS:
        return False, "Brand account (too large)"

    if contains_any(profile.biography, SPAM_KEYWORDS):
        return False, "Spam bio"

    if not contains_any(profile.biography, FILTER_KEYWORDS):
        return False, "Not niche relevant"

    # Optional country filter
    if country_filter:
        if country_filter.lower() not in (profile.biography or "").lower():
            return False, f"Not in target country: {country_filter}"

    return True, None

def score_profile(profile: InstagramProfileInput):
    breakdown = {}

    # Follower Score
    f = profile.followersCount
    if f < 5000:
        follower_score = 10
    elif f < 20000:
        follower_score = 20
    else:
        follower_score = 30
    breakdown["follower_score"] = follower_score

    # Keyword Score
    matches = count_matches(profile.biography, SCORE_KEYWORDS)
    keyword_score = min(matches * 5, 25)
    breakdown["keyword_score"] = keyword_score

    # Business Bonus
    business_bonus = 10 if profile.isBusinessAccount else 0
    breakdown["business_bonus"] = business_bonus

    # Verified Bonus
    verified_bonus = 5 if profile.isVerified else 0
    breakdown["verified_bonus"] = verified_bonus

    # Activity Score
    activity_score = 0
    if profile.postsCount and profile.postsCount > 100:
        activity_score += 5
    if profile.highlightReelCount and profile.highlightReelCount > 3:
        activity_score += 5
    if profile.externalUrls and len(profile.externalUrls) > 0:
        activity_score += 5
    breakdown["activity_score"] = activity_score

    # Engagement Score
    if profile.followsCount > 0:
        ratio = profile.followersCount / profile.followsCount
    else:
        ratio = float("inf")

    if ratio > 5:
        engagement_score = 15
    elif ratio > 2:
        engagement_score = 10
    elif ratio > 1:
        engagement_score = 5
    else:
        engagement_score = 0

    breakdown["engagement_score"] = engagement_score

    total_score = sum(breakdown.values())
    return total_score, breakdown

# ---------- API ----------
@app.post("/score_clippers", response_model=FinalOutput)
async def score_clippers(data: ApifyInput):

    total_received = len(data.profiles)
    valid_profiles = []
    rejected_profiles = []

    # Filtering
    for profile in data.profiles:
        valid, reason = filter_profile(profile, data.country_filter)
        if valid:
            valid_profiles.append(profile)
        else:
            rejected_profiles.append(
                RejectedProfile(username=profile.username, reason=reason)
            )

    # Scoring
    scored = []
    for profile in valid_profiles:
        score, breakdown = score_profile(profile)
        scored.append((profile, score, breakdown))

    scored.sort(key=lambda x: x[1], reverse=True)

    # Top 20
    top_output = []
    for idx, (profile, score, breakdown) in enumerate(scored[:20], start=1):
        top_output.append(
            TopProfileOutput(
                username=profile.username,
                followers=profile.followersCount,
                score=score,
                rank=idx,
                businessCategory=profile.businessCategoryName or "",
                verified=profile.isVerified,
                reason=ScoreBreakdown(**breakdown),
            )
        )

    return FinalOutput(
        total_profiles_received=total_received,
        total_profiles_after_filter=len(valid_profiles),
        top_20=top_output,
        rejected_profiles=rejected_profiles,
    )

# ---------- Railway / Render Safe Run ----------
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))  # IMPORTANT
    uvicorn.run(app, host="0.0.0.0", port=port)
