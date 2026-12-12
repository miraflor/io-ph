# From supply and use tables to an input-output table

This page explains how io-ph turns supply and use tables into a symmetric input-output table, and what the PSA files show about the transformation PSA used. Implemented in `src/io_ph/matrices.py` (`SUT`, `SUT.to_io`); the inputs come from `Database.sut` in `src/io_ph/store.py`.

## The question

Supply and use tables describe the economy with two lists at once: products (what is made) and industries (who makes it). The supply table says how much of each product each industry makes; the use table says how much of each product each industry uses, and what final users buy. An input-output table needs one list on both axes.

The difficulty is secondary production. When an industry makes a product that another industry mainly makes (a sugar mill that also makes electricity, for example), whose input structure should that product carry? Each answer gives a different model.

## The models

In words first, then in symbols. *V* is the make matrix (industries by products: the transpose of PSA's supply table), *U* is intermediate use (products by industries), *q* is the output of each product, *g* the output of each industry, a hat (`^`) puts a vector on a diagonal, and `'` is the transpose.

| Model | Result | Assumption | Intermediate flows |
| --- | --- | --- | --- |
| A | product by product | **product technology**: a product has the same input structure whichever industry makes it | `Z = U (V')⁻¹ q^` |
| B | product by product | **industry technology**: every product an industry makes has that industry's input structure | `Z = U g^⁻¹ V` |
| C | industry by industry | **fixed industry sales structure**: each industry sells its output in its own fixed pattern | `Z = g^ (V')⁻¹ U` |
| D | industry by industry | **fixed product sales structure**: a product is sold in the same pattern whichever industry makes it | `Z = V q^⁻¹ U` |

Final demand and value added are transformed consistently. For the industry by industry models, final demand and imports are moved from products to industries with the same matrix (`V q^⁻¹` for model D, `g^ (V')⁻¹` for model C), and value added stays by industry. For the product by product models, final demand stays by product, and value added is moved from industries to products (`W g^⁻¹ V` for model B, `W (V')⁻¹ q^` for model A). Every result is assembled with computed totals, so it balances exactly when the supply and use tables balance.

Models A and C need as many products as industries and an invertible make matrix; they can produce negative cells. Models B and D never produce negative cells.

## What PSA did

**2018.** The 2018 transaction table equals model D applied to the 2018 supply and use tables, for the intermediate block and for final demand (relative differences of about 2e-16; checks `model_D:2018` and `model_D_final_demand:2018`). So the 2018 table is industry by industry, although its rows carry product names. Model A applied to the same tables gives thousands of negative cells.

**1994.** The 1994 59-sector commodity by commodity table states the industry technology assumption ("Version 2"). Applying model B to the 1994 make matrix and commodity by industry use matrix gives the same grand total and the closest result of the models, but cells differ by up to 3.4 percent of the largest cell (model A 4.1, model D 3.9, model C 14.1). PSA's exact procedure is not in the files (check `model_B:1994`, issue `1994-transformation`).

## Using it

```python
import io_ph
db = io_ph.open(missing="zero")
s = db.sut(2018)              # V, U, final demand, imports, value added
s.product_balance()           # supply minus use for each product: about zero
d = s.to_io("D")              # equals db.transactions(2018)
a = s.to_io("A")              # product by product; a.meta["negative_cells"] > 0
```

From the command line: `io-ph --missing zero get 2018 sut-io --model B -o b2018.csv`, or `io-ph --missing zero get 1994 sut-io --model B`.

The 2018 supply and use tables can also be summed into the groups of a time series that includes 2018: `db.series([2006, 2018]).sut(2018)`.
