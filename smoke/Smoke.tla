---- MODULE Smoke ----
EXTENDS Integers
VARIABLE
  \* @type: Int;
  x
Init == x = 0
Next == x' = (x + 1) % 4
InRange == x \in 0..3
BelowThree == x < 3
====
