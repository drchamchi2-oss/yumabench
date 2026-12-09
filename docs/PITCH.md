# yumabench — pitch

Demo: <https://youtu.be/q-7UIHhEMY0> · Repo: <https://github.com/drchamchi2-oss/yumabench>

## The problem

Every subnet launch is a bet on an untested economy. A team spends registration TAO,
gives up 18% of emissions to an owner split, and then discovers — weeks later, from a
metagraph — that the mechanism pays the wrong people:

* validators learned that copying last epoch's consensus earns a dividend without
  paying for evaluation;
* miners learned that resubmitting the best answer out-earns the miner who produced it;
* a colluding ring with a bit more than half of active stake sets consensus for everyone.

None of this is visible before launch, and on-chain experiments are expensive and slow:
you cannot A/B a mechanism when every test costs a registration and a tempo.

## The tool

`yumabench` is the missing test harness. It freezes a real subnet's state, reimplements
the epoch in readable Python, proves the reimplementation against the chain's own stored
vectors, then runs adversarial populations against the mechanism for as many epochs as
you like — in under a second, offline.

Three things make it useful rather than decorative:

1. **It is verified.** 100% / 98.4% / 96.5% exact reproduction of mainnet subnet 1's
   consensus / incentive / dividends, and the test suite fails if that drops.
2. **It speaks the language of the decision.** "Does a copier out-earn an honest miner
   per unit cost?" / "What share of dividends goes to validators who do not evaluate?" —
   not "here is a simulation".
3. **It is small enough to argue with.** Six scenarios, four mechanisms, 19 tests, one
   dependency (numpy). A subnet team can add their own adversary in twenty lines.

## What it already shows

* Copying consensus pays **+25.7% dividend per unit stake**, and the advantage compounds
  as bonds accumulate — the structural reason validator evaluation is under-supplied.
* Three validators with more than `1 - kappa` of stake take **100%** of miner emission.
* Under the chain's default reward rule a copier miner earns **6× per unit cost** what an
  honest miner earns; `topk` and `threshold` make it **worse** (copiers pass both filters
  because the subnet observes output, not effort), while a concave transform cuts both
  the copier share and the Gini.

## Who pays for it

| customer | what they buy |
|---|---|
| **New subnet teams** (100+ registered subnets, dozens launching per quarter) | a pre-launch audit of their mechanism: one report, the run that produced it, and a recommendation |
| **Existing subnet owners** tuning hyper-parameters (`kappa`, bonds MA, min weights) | a sweep: which setting change reduces copier share without killing honest retention |
| **Validators and miners choosing where to point stake/hash** | "which subnet pays an honest participant best" — a comparable score across subnets |
| **Analysts and funds** underwriting TAO/subnet tokens | mechanism risk as a line item instead of a vibe |

The natural monetisation is a paid audit (a fixed fee per launch, or a subscription for
ongoing parameter sweeps), with the open-source tool as the top of the funnel. The
hackathon build already produces the artefact that audit delivers: fidelity check,
attack matrix, mechanism comparison, and a written recommendation.

## Roadmap to mainnet-grade

1. **v0.2** — commit-reveal timing and liquid-alpha/Yuma3 exactness; multi-subnet
   sweeps; a `--hyperparam` grid search that outputs the Pareto front of
   (copier share, honest retention).
2. **v0.3** — live mode: watch a subnet's epochs from the chain and alert when an
   adversary signature appears (copier advantage crossing zero, ring stake crossing
   `1 - kappa`).
3. **v1.0** — mechanism templates a team can deploy: a reference `Validator` scoring
   module plus the simulation that justifies its parameters, published together.

Nothing in the roadmap needs a chain to develop, which is why the tool can be built and
trusted by people who are not yet ready to spend TAO.
