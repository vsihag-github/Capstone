| strategy | items | calls | tokens | high_confidence_wrong_rate | invalid_output_events | outcome_accuracy | pass_rate | top1_recall_single |
|---|---|---|---|---|---|---|---|---|
| a: structured output + few-shot | 20 | 20 | 63699 | 0.200 (0.050 to 0.400), n=20 | 0.000, n=20 | 0.850 (0.700 to 1.000), n=20 | 0.800 (0.600 to 0.950), n=20 | 1.000 (1.000 to 1.000), n=14 |
| b: chain of thought + self-consistency | 20 | 55 | 180345 | 0.100 (0.000 to 0.250), n=20 | 5.000, n=20 | 0.450 (0.250 to 0.650), n=20 | 0.400 (0.200 to 0.600), n=20 | 0.500 (0.214 to 0.786), n=14 |
| c: decomposition | 20 | 48 | 129586 | 0.450 (0.250 to 0.650), n=20 | 10.000, n=20 | 0.850 (0.700 to 1.000), n=20 | 0.550 (0.350 to 0.750), n=20 | 0.714 (0.500 to 0.929), n=14 |

Synthetic shop data; intervals are paired-bootstrap where reported.
