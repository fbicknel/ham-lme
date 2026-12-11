"""Answer identity, correctness and CREG are separate concerns."""
from itertools import permutations

import pytest

from ham_lme import answer_formats as fmt
from ham_lme.engine import Question, evaluate

SINGLE = fmt.SINGLE_CHOICE
MULTI = fmt.MULTIPLE_SELECTION


@pytest.mark.parametrize("ids,correct,position", [
    (("true","false"),"true",1),
    (("false","true"),"true",2),
    (("a","b","c"),"c",3),
    (("a","b","c","d","e"),"e",5),
    (tuple("id-"+str(n) for n in range(30)),"id-29",30),
])
def test_single_choice_variable_count(ids,correct,position):
    key=fmt.ChoiceKey(SINGLE,(correct,))
    result=fmt.evaluate_choice(key,ids,fmt.ChoiceResponse((position,)))
    assert result==fmt.ChoiceEvaluation(SINGLE,(position,),(correct,),True)
    wrong=1 if position!=1 else 2
    assert not fmt.evaluate_choice(key,ids,fmt.ChoiceResponse((wrong,))).correct


@pytest.mark.parametrize("positions,expected", [
    ((1,3),True), ((3,1),True), ((1,),False), ((1,2,3),False),
    ((2,4),False), ((1,2,3,4),False),
])
def test_multiple_selection_exact_set(positions,expected):
    ids=("right-2","wrong-1","right-1","wrong-2")
    result=fmt.evaluate_choice(fmt.ChoiceKey(MULTI,("right-1","right-2")),
                               ids,fmt.ChoiceResponse(positions))
    assert result.correct is expected
    assert result.displayed_positions==tuple(sorted(positions))
    assert result.original_ids==tuple(ids[i-1] for i in sorted(positions))


def test_multiple_selection_one_correct_or_all_correct():
    ids=("a","b","c")
    assert fmt.evaluate_choice(fmt.ChoiceKey(MULTI,("b",)),ids,
                               fmt.ChoiceResponse((2,))).correct
    assert fmt.evaluate_choice(fmt.ChoiceKey(MULTI,ids),ids,
                               fmt.ChoiceResponse((3,1,2))).correct


def test_choice_identity_independent_of_all_permutations():
    key=fmt.ChoiceKey(MULTI,("a","c"))
    for ids in permutations(("a","b","c","d")):
        positions=tuple(i for i,c in enumerate(ids,1) if c in key.correct_ids)
        result=fmt.evaluate_choice(key,ids,fmt.ChoiceResponse(positions))
        assert result.correct and set(result.original_ids)==set(key.correct_ids)


@pytest.mark.parametrize("kind,ids", [
    ("free-text",("a",)), ("numeric",("a",)), ("matching",("a",)),
    ("ordering",("a",)), (SINGLE,()), (SINGLE,("a","b")),
    (MULTI,()), (MULTI,("a","a")), (MULTI,(" ",)),
    (MULTI,(" a",)), (MULTI,(None,)), (SINGLE,"a"),
])
def test_invalid_or_unsupported_keys(kind,ids):
    with pytest.raises(ValueError):
        fmt.ChoiceKey(kind,ids)


@pytest.mark.parametrize("positions", [(), (0,), (-1,), (True,), (1.0,),
                                      ("1",), (1,1), [1]])
def test_invalid_response_rejected(positions):
    with pytest.raises(ValueError):
        fmt.ChoiceResponse(positions)


@pytest.mark.parametrize("ids,positions", [
    (("a",),(1,)), (("a","a"),(1,)), (("b","c"),(1,)),
    (("a","b"),(3,)), (("a","b"),(1,2)), (("a",None),(1,)),
])
def test_invalid_presentation_or_selection(ids,positions):
    with pytest.raises(ValueError):
        fmt.evaluate_choice(fmt.ChoiceKey(SINGLE,("a",)),ids,
                            fmt.ChoiceResponse(positions))


@pytest.mark.parametrize("confidence", ["C","R","E","G"])
def test_confidence_separate_from_score(confidence):
    key=fmt.ChoiceKey(MULTI,("a","c"))
    ids=("c","b","a")
    response=fmt.ChoiceResponse((1,3))
    score=fmt.evaluate_choice(key,ids,response)
    learning=fmt.evaluate_learning(key,ids,response,confidence)
    assert learning.answer==score and learning.correct
    assert learning.confidence==confidence
    assert not hasattr(score,"confidence")


@pytest.mark.parametrize("confidence", [None,"","c","X",True])
def test_invalid_learning_confidence(confidence):
    with pytest.raises(ValueError,match="confidence"):
        fmt.evaluate_learning(fmt.ChoiceKey(SINGLE,("a",)),("a","b"),
                              fmt.ChoiceResponse((1,)),confidence)


def test_legacy_attempt_contract_all_display_positions():
    for ids in permutations("ABCD"):
        q=Question(1,"T-fixture","T","fixture","Question?",
                   tuple((c,"choice "+c) for c in ids),"C",None)
        for display,original in zip("ABCD",ids):
            for confidence in "CREG":
                attempt=evaluate(q,display+"-"+confidence)
                assert attempt.question==q and attempt.displayed_choice==display
                assert attempt.original_choice==original and attempt.confidence==confidence
                assert attempt.correct==(original=="C")
