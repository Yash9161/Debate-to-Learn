"""Evaluation metrics against known (textbook) values."""
import pytest

from backend.ai.metrics import cohen_kappa, dcg, ndcg_at_k, precision_at_k, precision_recall_f1, rater_pairs


def test_ndcg_wikipedia_example():
    # Wikipedia "Discounted cumulative gain": relevances 3,2,3,0,1,2 -> DCG6 = 6.861, ideal 3,3,2,2,1,0 -> IDCG6 = 7.141
    gains = [3, 2, 3, 0, 1, 2]
    assert dcg(gains) == pytest.approx(6.861, abs=1e-3)
    assert dcg(sorted(gains, reverse=True)) == pytest.approx(7.141, abs=1e-3)
    assert ndcg_at_k(gains, 6) == pytest.approx(0.961, abs=1e-3)


def test_ndcg_edge_cases():
    assert ndcg_at_k([2, 2, 0], 3) == 1.0                 # already ideal
    assert ndcg_at_k([0, 0], 2) is None                    # nothing relevant: undefined, not 0
    assert ndcg_at_k([], 5) is None
    assert ndcg_at_k([0, 2], 1) == 0.0                     # the relevant item is just below the cut
    assert ndcg_at_k([0, 2], 2) == pytest.approx((2 / 1.5849625) / 2, abs=1e-4)


def test_precision_at_k():
    assert precision_at_k([True, False, True, True], 3) == pytest.approx(0.6667, abs=1e-4)
    assert precision_at_k([True], 5) == 1.0                # k cut to the judged list
    assert precision_at_k([], 5) is None


def test_cohen_kappa_wikipedia_example():
    # Wikipedia "Cohen's kappa": 50 items, yes/yes 20, yes/no 5, no/yes 10, no/no 15 -> kappa = 0.4
    pairs = [("y", "y")] * 20 + [("y", "n")] * 5 + [("n", "y")] * 10 + [("n", "n")] * 15
    k = cohen_kappa(pairs)
    assert k["observed"] == 0.7 and k["expected"] == 0.5 and k["kappa"] == pytest.approx(0.4)


def test_kappa_edge_cases():
    assert cohen_kappa([])["kappa"] is None
    assert cohen_kappa([("a", "a"), ("a", "a")])["kappa"] is None          # p_e = 1: undefined
    assert cohen_kappa([("a", "b"), ("b", "a")])["kappa"] == pytest.approx(-1.0)


def test_pooled_rater_pairs_equal_fleiss_for_two_raters():
    items = {1: ["accept", "accept"], 2: ["accept", "reject"], 3: ["reject", "reject"], 4: ["accept", "accept"]}
    pairs = rater_pairs(items)
    assert len(pairs) == 8
    # Fleiss' kappa by hand: P_bar = 3/4; p(accept) = 5/8, p(reject) = 3/8 -> P_e = 34/64
    p_e = (5 / 8) ** 2 + (3 / 8) ** 2
    assert cohen_kappa(pairs)["kappa"] == pytest.approx((0.75 - p_e) / (1 - p_e), abs=1e-4)
    assert rater_pairs({1: ["accept"]}) == []                              # one rater: nothing to compare


def test_precision_recall_f1_known_counts():
    pairs = [(0.9, True), (0.8, False), (0.4, True), (0.2, False)]
    m = precision_recall_f1(pairs, 0.5)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5
    assert precision_recall_f1([(0.1, False)], 0.5)["precision"] is None
