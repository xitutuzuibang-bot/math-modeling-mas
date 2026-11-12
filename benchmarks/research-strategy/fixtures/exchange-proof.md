# Derivation on the stated domain

Let M = A(0) + B(0) and s = a+b > 0. Adding the two equations gives
(A+B)' = 0, so A+B = M. With J = aA-bB, the equations give
J' = a(-J)-b(J) = -sJ. Thus J(t) = J(0) exp(-st).

From J = sA-bM,

    A(t) = bM/s + (A(0)-bM/s) exp(-st)
    B(t) = aM/s + (B(0)-aM/s) exp(-st).

Since exp(-st) is in (0,1] for finite t >= 0, each amount is a convex
combination of its initial and equilibrium values. These values are
nonnegative under the stated assumptions. Substituting the expressions at
t=0 gives the original initial values, and differentiating yields the
original two equations.

For this closed linear model, total amount is conserved, amounts stay
nonnegative, and signed net flux satisfies J(t)=J(0) exp(-(a+b)t).
