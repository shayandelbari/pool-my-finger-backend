"""C.Flo, the weekly consistency score on Home (Consistency Focused eLO).

Layout:
    rules.py   the constants and one week's update (pure)
    replay.py  every finished week, in order: scored, flex, missed, paused, no goal (pure)
    service.py builds the weeks from goals and swims for GET /me/cflo (reads only)
"""
