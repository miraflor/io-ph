# Transaction tables, technical coefficients and the Leontief inverse

This page explains the quantities io-ph computes for every year and every time series, and the conventions it follows. Implemented in `src/io_ph/matrices.py` (`Table`, `coefficients`, `leontief`, `assemble`).

## What a transaction table records

A transaction table answers the question "who sells what to whom, in one year?". Its parts:

- **Intermediate block.** Row sector *i*, column sector *j*: the value of what sector *j* buys from sector *i* to use up in production.
- **Final demand columns.** What households, government, investment (capital formation), changes in inventories and exports take from each sector. Imports appear as a final demand column too: in the PSA tables used here, the intermediate and final flows include imported goods, so imports are subtracted to reach domestic output.
- **Value added rows.** What each sector pays to labour (compensation of employees), keeps as gross operating surplus (with or without depreciation shown apart), and pays as taxes less subsidies on production.
- **Totals.** Total output by row, total input by column. In a balanced table they are equal for every sector.

Example where the balance holds: in every PSA table from 1994 to 2018, total input equals total output in every sector (checks `identity:*`). Example where it fails: the 1990 tables, which print neither totals nor most final demand values.

## Technical coefficients

The question: how many pesos of input from sector *i* does sector *j* use to make one peso of its output?

The answer divides each column of the intermediate block by the total output of the column's sector:

> technical coefficient of *i* in *j* = (purchases of *j* from *i*) / (total output of *j*)

In symbols, with *z* the intermediate flows and *x* total output: `a_ij = z_ij / x_j`. io-ph also divides the value added rows by output, which gives the ratio rows PSA prints in its coefficient tables (intermediate cost ratio, value added ratio).

A sector with zero output and no inputs is absent that year; its coefficients are set to 0 so that the inverse can still be computed. A sector with zero output but some inputs is inconsistent; its coefficients are left missing, and the inverse refuses to compute.

## The Leontief inverse, step by step

The question: if final users want one more peso of sector *j*'s output, how much must every sector produce, counting the inputs needed to make the inputs?

Total output of each sector is what other sectors buy from it plus what final users buy from it.

    x = Z·1 + f          (x: total output; Z: intermediate flows; f: final demand net of imports)

Each column of purchases is a fixed share of the buyer's output, by the definition of coefficients.

    Z = A · diag(x)      (A: technical coefficients; diag(x): output on the diagonal)

So the row sums of purchases are coefficients times output.

    Z·1 = A·x            (A: technical coefficients; x: total output)

Put this into the first line.

    x = A·x + f          (x: total output; A: technical coefficients; f: final demand)

Move the output terms to one side.

    x − A·x = f          (same symbols)

Factor the output vector out.

    (I − A)·x = f        (I: identity matrix; A: technical coefficients)

Solve for output.

    x = (I − A)⁻¹ · f    (the Leontief inverse is L = (I − A)⁻¹)

Read column *j* of the Leontief inverse *L*: the output each sector must produce, directly and indirectly, to deliver one peso of sector *j*'s product to final users. Its column sum is the output multiplier of *j* (`io_ph.output_multipliers`).

The inverse exists when the economy is productive, which holds for real tables: every column of *A* adds up to less than one, because every sector also pays value added.

Example where it works: the inverses computed by io-ph equal PSA's published inverses for 1994, 2000, 2006 and 2018 (differences below 2e-8, from rounding in the published coefficients). Example where it fails: 1990, whose coefficients cannot be computed.

## Why ratios are never added

When sectors are summed into groups (time series, coarser levels), flows are summed first and ratios recomputed afterwards. A coefficient is a ratio, and ratios do not add: if sector *a* uses 0.2 peso of steel per peso of output and sector *b* uses 0.4, the group of *a* and *b* uses neither 0.6 nor 0.3, but a weighted average that depends on their outputs. So the coefficients of a group are computed from the summed flows divided by the summed output, and the group's inverse from those coefficients.

## Units and signs

Tables keep their published unit (`meta["unit"]`); `Table.in_million()` converts flows to million pesos with the factor in the table register. Time series are always in million pesos.

Imports are printed with different signs: negative entries in 1994 and 2000, positive numbers that are subtracted in 2006, 2012 and 2018. The vocabulary stores a sign for every imports column, and every table assembled by io-ph (time series, supply and use transformations) shows imports as positive numbers in a column named `imports`, with `total_output = intermediate demand + final demand excluding imports − imports`.
