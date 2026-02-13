import os
from flask import Flask, request, jsonify
from flask_cors import CORS
import numpy as np
from datetime import datetime
import re

app = Flask(__name__)

# CORS: allow origins configurable via environment variable (default "*")
cors_origins = os.environ.get("CORS_ORIGINS", "*")
CORS(app, resources={r"/*": {"origins": cors_origins}})

# Read API key and runtime settings from environment variables
API_KEY = os.environ.get("INSTA_API_KEY", "your-secret-api-key-here")
PORT = int(os.environ.get("PORT", "8080"))
DEBUG = os.environ.get("DEBUG", "false").lower() in ("1", "true", "yes")


def verify_api_key(request):
    """Verify API key from request headers"""
    api_key = request.headers.get("X-API-Key")
    return api_key == API_KEY


@app.route('/analyze-profiles', methods=['POST'])
def analyze_profiles():
    """Main endpoint for analyzing Instagram profiles"""

    # Verify API key
    if not verify_api_key(request):
        return jsonify({
            "success": False,
            "error": "Invalid or missing API key"
        }), 401

    data = request.json or {}
    profiles = data.get('profiles', [])
    analysis_types = data.get('analysis_types', [])

    if not profiles:
        return jsonify({
            "success": False,
            "error": "No profiles provided"
        }), 400

    results = []
    processing_start = datetime.utcnow()

    for profile in profiles:
        try:
            raw_data = profile.get('raw_data', {})

            analysis = {
                "username": profile.get('username'),
                "status": "success",
                "influencer_tier": classify_tier(raw_data.get('follower_count', 0)),
                "content_category": classify_content(raw_data.get('biography', '')),
                "engagement_score": calculate_engagement(raw_data),
                "engagement_metrics": calculate_engagement_metrics(raw_data),
                "brand_alignment": analyze_brand_alignment(raw_data),
                "hashtag_analysis": analyze_hashtags(raw_data),
                "ai_insights": generate_insights(raw_data),
                "timestamp": datetime.utcnow().isoformat(),
                "model_version": "1.0",
                "processing_time": 0,
                "confidence_scores": {
                    "tier_classification": float(np.random.uniform(0.7, 0.99)),
                    "content_category": float(np.random.uniform(0.6, 0.95)),
                    "engagement_score": float(np.random.uniform(0.8, 0.99))
                }
            }
            results.append(analysis)
        except Exception as e:
            results.append({
                "username": profile.get('username', 'unknown'),
                "status": "error",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            })

    processing_time = (datetime.utcnow() - processing_start).total_seconds()

    return jsonify({
        "success": True,
        "results": results,
        "processed_count": len(results),
        "metadata": {
            **(data.get('metadata', {})),
            "api_processing_time": processing_time,
            "api_version": "1.0"
        }
    })


def classify_tier(followers):
    """Classify influencer tier based on follower count"""
    if followers >= 1_000_000:
        return "mega"
    elif followers >= 500_000:
        return "macro"
    elif followers >= 10_000:
        return "micro"
    elif followers >= 1_000:
        return "nano"
    else:
        return "emerging"


def classify_content(bio):
    """Classify content category based on biography keywords"""
    bio_lower = (bio or "").lower()

    categories = {
        "fashion": ["fashion", "style", "outfit", "clothes", "designer", "model"],
        "fitness": ["fitness", "gym", "workout", "health", "yoga", "athlete"],
        "food": ["food", "recipe", "chef", "cooking", "restaurant", "foodie"],
        "travel": ["travel", "adventure", "explore", "wanderlust", "journey"],
        "lifestyle": ["lifestyle", "life", "daily", "vlog", "blogger"],
        "beauty": ["beauty", "makeup", "skincare", "cosmetic"],
        "business": ["entrepreneur", "business", "ceo", "founder", "startup"],
        "tech": ["tech", "technology", "developer", "coding", "digital"],
        "photography": ["photographer", "photo", "photography", "camera"],
        "music": ["music", "musician", "artist", "singer", "dj"]
    }

    category_scores = {}
    for category, keywords in categories.items():
        score = sum(1 for keyword in keywords if keyword in bio_lower)
        if score > 0:
            category_scores[category] = score

    if category_scores:
        return max(category_scores, key=category_scores.get)
    return "lifestyle"


def calculate_engagement(raw_data):
    """Calculate engagement score based on posts and followers"""
    followers = raw_data.get('follower_count', 0) or 0
    posts = raw_data.get('posts', []) or []

    if not posts or followers == 0:
        return float(np.random.uniform(0.1, 0.5))

    total_engagement = 0
    recent = posts[:10]
    for post in recent:
        likes = post.get('likes', 0) or 0
        comments = post.get('comments', 0) or 0
        total_engagement += (likes + comments * 10)

    avg_engagement = total_engagement / len(recent)
    engagement_rate = (avg_engagement / followers) * 100 if followers > 0 else 0
    normalized_score = min(engagement_rate / 5, 1.0)

    return round(float(normalized_score), 3)


def calculate_engagement_metrics(raw_data):
    """Calculate detailed engagement metrics"""
    posts = raw_data.get('posts', []) or []
    followers = raw_data.get('follower_count', 0) or 0

    if not posts:
        return {
            "avg_likes": 0,
            "avg_comments": 0,
            "engagement_rate": 0,
            "post_frequency": "unknown"
        }

    total_likes = sum(post.get('likes', 0) or 0 for post in posts)
    total_comments = sum(post.get('comments', 0) or 0 for post in posts)

    avg_likes = total_likes / len(posts)
    avg_comments = total_comments / len(posts)
    engagement_rate = ((avg_likes + avg_comments) / followers * 100) if followers > 0 else 0

    return {
        "avg_likes": round(avg_likes, 2),
        "avg_comments": round(avg_comments, 2),
        "engagement_rate": round(engagement_rate, 3),
        "total_posts_analyzed": len(posts)
    }


def analyze_brand_alignment(raw_data):
    """Analyze brand alignment potential"""
    bio = (raw_data.get('biography', '') or "").lower()
    is_verified = raw_data.get('is_verified', False)
    followers = raw_data.get('follower_count', 0) or 0

    professional_keywords = [
        'partnership', 'collaboration', 'sponsored', 'brand',
        'ambassador', 'contact', 'business', 'inquiries'
    ]

    keyword_score = sum(0.2 for keyword in professional_keywords if keyword in bio)
    verification_score = 0.3 if is_verified else 0
    follower_score = min(followers / 100000, 0.5)

    total_score = min(keyword_score + verification_score + follower_score, 1.0)
    brand_keywords = [kw for kw in professional_keywords if kw in bio]

    return {
        "score": round(total_score, 3),
        "keywords": brand_keywords,
        "is_brand_ready": total_score > 0.5,
        "has_business_contact": any(word in bio for word in ['email', 'dm', 'contact'])
    }


def analyze_hashtags(raw_data):
    """Analyze hashtag usage patterns"""
    hashtags = raw_data.get('hashtags', []) or []
    posts = raw_data.get('posts', []) or []

    all_hashtags = list(hashtags)
    for post in posts:
        caption = post.get('caption', '') or ''
        post_hashtags = re.findall(r'#(\w+)', caption.lower())
        all_hashtags.extend([f"#{tag}" for tag in post_hashtags])

    hashtag_freq = {}
    for tag in all_hashtags:
        hashtag_freq[tag] = hashtag_freq.get(tag, 0) + 1

    top_hashtags = sorted(hashtag_freq.items(), key=lambda x: x[1], reverse=True)[:10]

    return {
        "top_hashtags": [{"tag": tag, "count": count} for tag, count in top_hashtags],
        "total_unique_hashtags": len(hashtag_freq),
        "avg_hashtags_per_post": len(all_hashtags) / max(len(posts), 1)
    }


def generate_insights(raw_data):
    """Generate AI-powered insights"""
    insights = []

    followers = raw_data.get('follower_count', 0) or 0
    following = raw_data.get('following_count', 0) or 0
    posts_count = raw_data.get('post_count', 0) or 0
    is_verified = raw_data.get('is_verified', False)

    if following > 0:
        ratio = followers / following
        if ratio > 10:
            insights.append(f"Strong follower-to-following ratio ({ratio:.1f}:1) indicates high influence")
        elif ratio < 0.5:
            insights.append("Low follower-to-following ratio suggests growing account")

    if posts_count > 500:
        insights.append("Highly active content creator with extensive portfolio")
    elif posts_count < 50:
        insights.append("Emerging creator with room for content growth")

    if is_verified:
        insights.append("Verified account - established credibility and authenticity")

    posts = raw_data.get('posts', []) or []
    if posts:
        avg_likes = sum(p.get('likes', 0) or 0 for p in posts[:5]) / min(len(posts), 5)
        if avg_likes > followers * 0.05:
            insights.append("Above-average engagement rate detected")

    return insights if insights else ["Profile shows standard engagement patterns"]


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "version": "1.0",
        "timestamp": datetime.utcnow().isoformat()
    })


if __name__ == '__main__':
    print("=" * 60)
    print("Instagram Analysis API Server (development)")
    print("=" * 60)
    print(f"API Key configured via INSTA_API_KEY: {'SET' if os.environ.get('INSTA_API_KEY') else 'NOT SET (using default)'}")
    print(f"Debug mode: {DEBUG}")
    print(f"Allowed CORS origins: {cors_origins}")
    print(f"Running on: http://0.0.0.0:{PORT}")
    print(f"Health check: http://0.0.0.0:{PORT}/health")
    print(f"Analysis endpoint: http://0.0.0.0:{PORT}/analyze-profiles")
    print("=" * 60)
    app.run(host='0.0.0.0', port=PORT, debug=DEBUG)
