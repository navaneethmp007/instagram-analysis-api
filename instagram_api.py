from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import json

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
    externalUrls: Optional[List[Dict[str, Any]]] = None
    postsCount: Optional[int] = 0
    highlightReelCount: Optional[int] = 0

class ApifyInput(BaseModel):
    # Accept raw dicts from n8n/Apify — we'll normalize before creating InstagramProfileInput
    profiles: List[Dict[str, Any]]
    country_filter: Optional[str] = None  # optional region filter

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
def _to_int(v: Any, default: int = 0) -> int:
    if v is None:
        return default
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        try:
            # strip commas/spaces
            return int(v.strip().replace(",", ""))
        except Exception:
            try:
                return int(float(v.strip()))
            except Exception:
                return default
    return default

def _to_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        v2 = v.strip().lower()
        return v2 in ("true", "1", "yes", "y", "t")
    return False

def _to_str(v: Any) -> str:
    if v is None:
        return ""
    return str(v)

def _to_external_urls(v: Any) -> List[Dict[str, Any]]:
    # Accept:
    # - already a list of dicts
    # - a JSON string representing a list
    # - a string like "[]" or "" -> return []
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s == "" or s == "[]" or s.lower() == "none":
            return []
        # sometimes n8n writes a JSON-like string with single quotes or [object Object]
        # try json.loads, else return empty list
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return parsed
            # if parsed is a dict, wrap
            if isinstance(parsed, dict):
                return [parsed]
        except Exception:
            # handle possible "[object Object], [object Object]" -> return empty
            return []
    # fallback
    return []

def contains_any(text: str, keywords: List[str]) -> bool:
    text = (text or "").lower()
    return any(k in text for k in keywords)

def count_matches(text: str, keywords: List[str]) -> int:
    text = (text or "").lower()
    return sum(1 for k in keywords if k in text)

def normalize_profile(raw: Dict[str, Any]) -> InstagramProfileInput:
    """Convert fields from raw input (often strings) into proper types and build model."""
    # pull fields with fallbacks
    username = _to_str(raw.get("username") or raw.get("ownerUsername") or raw.get("ownerUsername") or raw.get("url") or "")
    biography = _to_str(raw.get("biography") or raw.get("bio") or raw.get("description") or "")
    profilePicUrl = raw.get("profilePicUrl") or raw.get("displayUrl") or raw.get("profilePic") or None

    followersCount = _to_int(raw.get("followersCount") or raw.get("followers") or raw.get("followerCount"))
    followsCount = _to_int(raw.get("followsCount") or raw.get("followingCount") or raw.get("follows"))
    postsCount = _to_int(raw.get("postsCount") or raw.get("mediaCount") or raw.get("postCount"))
    highlightReelCount = _to_int(raw.get("highlightReelCount") or raw.get("highlightCount"))

    isBusinessAccount = _to_bool(raw.get("isBusinessAccount") or raw.get("business") or raw.get("is_business_account"))
    isVerified = _to_bool(raw.get("isVerified") or raw.get("verified"))
    private = _to_bool(raw.get("private"))

    businessCategoryName = _to_str(raw.get("businessCategoryName") or raw.get("category") or "")

    externalUrls = _to_external_urls(raw.get("externalUrls") or raw.get("external_urls") or raw.get("externalLinks") or raw.get("external"))

    # create model (Pydantic will validate shape)
    normalized = InstagramProfileInput(
        username=username,
        followersCount=followersCount,
        followsCount=followsCount if followsCount != 0 else followersCount,  # fallback if followsCount missing
        biography=biography,
        isBusinessAccount=isBusinessAccount,
        businessCategoryName=businessCategoryName,
        isVerified=isVerified,
        private=private,
        profilePicUrl=profilePicUrl,
        externalUrls=externalUrls,
        postsCount=postsCount,
        highlightReelCount=highlightReelCount
    )
    return normalized

# ---------- Filtering & Scoring ----------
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

# ---------- API Endpoint ----------
@app.post("/score_clippers", response_model=FinalOutput)
async def score_clippers(data: ApifyInput):
    """
    Accept raw profile dicts (often strings from n8n / Apify), normalize types,
    filter, score, and return top profiles.
    """
    # Normalize all input profiles first (type-casting tolerant)
    normalized_profiles: List[InstagramProfileInput] = []
    for raw in data.profiles:
        try:
            normalized = normalize_profile(raw)
            normalized_profiles.append(normalized)
        except Exception as e:
            # If a single profile can't be normalized, skip it but record reason later
            # We'll convert to a minimal rejected entry below
            # Store raw username if present
            nm = raw.get("username") or raw.get("ownerUsername") or raw.get("url") or "unknown"
            # Append as rejected by pushing to rejected list later
            normalized_profiles.append({"__rejected__": True, "username": nm, "reason": f"Normalization error: {e}"})

    total_received = len(data.profiles)
    valid_profiles: List[InstagramProfileInput] = []
    rejected_profiles: List[RejectedProfile] = []

    # Filtering
    for item in normalized_profiles:
        if isinstance(item, dict) and item.get("__rejected__"):
            rejected_profiles.append(RejectedProfile(username=item.get("username", "unknown"), reason=item.get("reason", "Normalization error")))
            continue

        profile: InstagramProfileInput = item
        valid, reason = filter_profile(profile, data.country_filter)
        if valid:
            valid_profiles.append(profile)
        else:
            rejected_profiles.append(RejectedProfile(username=profile.username, reason=reason))

    # Scoring
    scored: List[tuple] = []
    for profile in valid_profiles:
        score, breakdown = score_profile(profile)
        scored.append((profile, score, breakdown))

    scored.sort(key=lambda x: x[1], reverse=True)

    # Build top 20 output
    top_output: List[TopProfileOutput] = []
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

# ---------- Run (Railway/Render safe) ----------
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
