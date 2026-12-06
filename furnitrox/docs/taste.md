# Practical design rules

Numbers are free space in millimetres unless noted. Use them as defaults; the person's wishes win.

## Paths and clearances
- Main walkway 900 (minimum 750); a path past a single piece of furniture 600.
- In front of a wardrobe: 800 to open doors and stand; in front of drawers: 900.
- Around a double bed: 600-700 on both long sides and at the foot; a single bed may stand against a wall.
- Dining: 750-900 from the table edge to a wall or furniture behind a chair; 600 width per person.
- Sofa to coffee table 400-450; coffee table about 2/3 of the sofa length.
- Kitchen: 1000-1200 between counter runs or counter and island; sink-hob-fridge triangle short.
- Bathroom: 600-700 free in front of WC, basin and shower; WC centre ≥ 400 from a side wall.
- Door swings, balcony doors and windows stay clear (`write_version` warns).

## Sizes (typical)
- Sofa 2000-2600 × 900-1000; three-seater 2200+. Armchair 800-1000.
- Beds (mattress): single 900 × 2000, double 1400/1600/1800 × 2000.
- Dining table: 4 people 1200 × 800 or Ø1000-1100; 6 people 1800 × 900.
- Desk 1200-1600 × 600-750; desk chair needs 1000 behind the desk edge.
- Wardrobe depth 600 (hanging), 350-400 for shelves; kitchen base 600 deep, 870-920 high; wall units 350 deep.
- TV: viewing distance about 1.5-2.5 × the diagonal; centre near seated eye height (~1000-1100).
- Pictures: centre around 1450-1550 above the floor, or 200-300 above a sofa back.
- Rugs: front legs of the sofa and chairs on the rug; under a dining table 600 beyond the table edge.
- Curtains: from just below the ceiling to 10-20 above the floor, 150-250 wider than the window each side.

## Light and arrangement
- Desks and reading chairs beside a window (light from the side), not facing away from it.
- Don't block windows, radiators or balcony doors with tall furniture.
- Leave the view from the door open: tall pieces along the walls you see last.
- Group seating to talk (sofa + armchair at 90°) and to see the TV without turning.
- Check the evening view (`render_view ... light='evening'`): pendant over the dining table
  (shade bottom 650-750 above the table), lamps for corners the downlights miss.

## Communicating
- One idea per version; say in `rationale` what it improves and what it costs.
- When something is a guess (a size, a height), write it in `notes`.
