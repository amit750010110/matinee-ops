# Poster tagger card

**What it does:** names a film poster's main genre: thriller, kids, romance or documentary.

**Trained on:** 2,000 made-up posters from months 1 to 10 of Matinee's drawing script
(731 thriller, 580 kids, 600 romance, 89 documentary). Not real film art.

**Input:** 32 by 32 pixels in three colour planes (all red, then all green, then all blue), values 0 to 1.

**Scores:** 436 of 500 validation posters right. On the sealed posters 0.91, below a plain logistic
regression (0.93).

**Known faults**
- Month 12's new design: romance is wrong on 44 of 53 posters there, and on 2 of 81 in other months.
- Pixels sent in the browser's order, not as planes: 360 right out of 500, and no error.
- Documentaries are rare: 16 of 23 right.

**Not for:** real posters, or any genre outside the four.
