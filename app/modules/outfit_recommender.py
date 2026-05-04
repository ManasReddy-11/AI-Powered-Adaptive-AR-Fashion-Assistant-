"""
outfit_recommender.py
=====================
AI-Based Outfit Recommendation Engine

Provides three recommendation layers:
  1. Size Recommendation   – S / M / L from body measurements
  2. Colour Recommendation – curated palette based on detected skin tone
  3. Occasion Mapping      – maps user-chosen occasion to clothing category

The recommendation logic is rule-based and explainable — intentionally
designed to be transparent for academic presentation and viva examination.


"""

# ──────────────────────────────────────────────────────────────────────────────
# Occasion → category mapping
# Maps high-level social context to one of the app's clothing categories.
# ──────────────────────────────────────────────────────────────────────────────
OCCASION_MAP = {
    # Formal / professional contexts
    "office"    : "formal",
    "interview" : "formal",
    "wedding"   : "formal",
    "formal"    : "formal",
    "business"  : "formal",
    "meeting"   : "formal",

    # Casual / warm-weather contexts
    "casual"    : "summer",
    "beach"     : "summer",
    "picnic"    : "summer",
    "summer"    : "summer",
    "party"     : "summer",
    "college"   : "summer",

    # Cold-weather / outdoor contexts
    "winter"    : "winter",
    "trek"      : "winter",
    "outdoor"   : "winter",
    "cold"      : "winter",
    "snow"      : "winter",
}

# ──────────────────────────────────────────────────────────────────────────────
# Skin tone → recommended colour palettes
# Colours chosen for contrast and visual harmony principles
# ──────────────────────────────────────────────────────────────────────────────
COLOR_PALETTE = {
    "Light":  {
        "best"   : ["Navy Blue", "Burgundy", "Forest Green", "Charcoal"],
        "avoid"  : ["Pale Yellow", "Beige", "Very Light Pink"],
        "tip"    : "Deep, saturated tones create strong contrast on light skin.",
    },
    "Medium": {
        "best"   : ["White", "Coral", "Sky Blue", "Golden Yellow", "Olive Green"],
        "avoid"  : ["Muddy Brown", "Murky Grey"],
        "tip"    : "Both warm and cool hues complement medium skin tones well.",
    },
    "Olive":  {
        "best"   : ["Earthy Brown", "Teal", "Deep Purple", "Rust Orange", "Cream"],
        "avoid"  : ["Yellow-Green", "Neon Shades"],
        "tip"    : "Earth tones and jewel tones harmonise with olive undertones.",
    },
    "Dark":   {
        "best"   : ["Bright White", "Neon Yellow", "Pastel Pink", "Cobalt Blue"],
        "avoid"  : ["Dark Brown", "Very Dark Navy"],
        "tip"    : "High-contrast and vibrant colours pop beautifully on dark skin.",
    },
}

# ──────────────────────────────────────────────────────────────────────────────
# Size guidance texts shown in the HUD
# ──────────────────────────────────────────────────────────────────────────────
SIZE_GUIDANCE = {
    "S": "Slim fit recommended · Shoulder width ~36–38 cm",
    "M": "Regular fit recommended · Shoulder width ~39–44 cm",
    "L": "Relaxed fit recommended · Shoulder width ~45+ cm",
}


class OutfitRecommender:
    """
    Stateless recommendation engine.

    All methods are static — no instance state is required, making the class
    easy to use from the Flask request context.

    Example:
        rec = OutfitRecommender()

        size    = rec.recommend_size(measurements)
        colours = rec.recommend_colors("Medium")
        cat     = rec.occasion_to_category("office")
        bundle  = rec.full_recommendation(measurements, "Medium", "interview")
    """

    @staticmethod
    def recommend_size(measurements: dict) -> str:
        """
        Derive clothing size from body measurements dictionary.

        Uses relative shoulder width (shoulder_px / frame_width) as the
        primary signal. The range 0.22–0.32 covers M; below is S, above is L.
        """
        rel = measurements.get("rel_shoulder", 0.0)
        if rel < 0.22:
            return "S"
        elif rel < 0.32:
            return "M"
        return "L"

    @staticmethod
    def recommend_colors(skin_tone: str) -> dict:
        """
        Return the colour palette dictionary for the given skin tone.

        Returns dict with keys: 'best', 'avoid', 'tip'
        """
        return COLOR_PALETTE.get(skin_tone, COLOR_PALETTE["Medium"])

    @staticmethod
    def occasion_to_category(occasion: str) -> str:
        """
        Map an occasion string to one of the app's clothing categories.

        Falls back to 'summer' if the occasion is not found.
        """
        return OCCASION_MAP.get(occasion.lower().strip(), "summer")

    @staticmethod
    def size_guidance(size: str) -> str:
        """Return a human-readable size guidance string."""
        return SIZE_GUIDANCE.get(size, "")

    def full_recommendation(self, measurements: dict,
                            skin_tone: str, occasion: str) -> dict:
        """
        Produce a complete recommendation bundle in one call.

        Returns:
            dict with keys:
              size       – 'S', 'M', or 'L'
              guidance   – size guidance text
              category   – clothing category ('formal' / 'summer' / 'winter')
              colors     – dict with 'best', 'avoid', 'tip'
              skin_tone  – echoed back
        """
        size     = self.recommend_size(measurements)
        category = self.occasion_to_category(occasion)
        colors   = self.recommend_colors(skin_tone)

        return {
            "size"     : size,
            "guidance" : self.size_guidance(size),
            "category" : category,
            "colors"   : colors,
            "skin_tone": skin_tone,
        }
