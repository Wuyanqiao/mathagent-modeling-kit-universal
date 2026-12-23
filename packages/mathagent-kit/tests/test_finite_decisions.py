from fractions import Fraction as Q
from itertools import permutations,product
from random import Random

import pytest
from mathagent_kit import laboratory

d = laboratory._load("finite_decisions")


def test_maximum_expected_reward_from_all_policies():
    rng = Random(81)
    for _ in range(10):
        states = ["x","y"]
        stages = []
        for _ in range(3):
            menu = {}
            for name in states:
                menu[name]=[]
                for action in ["a","b"]:
                    k = rng.randrange(3)
                    menu[name].append(dict(id=action,value=rng.randrange(-2,6),transition=[k/2,1-k/2]))
            stages.append(menu)
        r = d.backward(states,["1/4","3/4"],stages,[2,-3],discount=".9",sense="max",unit="J")
        def evaluate(bits):
            total = 0
            for code in product([0,1],repeat=4):
                p,v = [Q(1,4),Q(3,4)][code[0]],0
                for t,i in enumerate(code[:3]):
                    chosen=stages[t][states[i]][bits[t*2+i]]
                    p *= Q(chosen["transition"][code[t+1]])
                    v += Q(9,10)**t * chosen["value"]
                total += p*(v+Q(9,10)**3*[2,-3][code[-1]])
            return total
        assert Q(r["value"])==max(map(evaluate,product([0,1],repeat=6)))
        assert sum(map(Q,r["discounted_contributions"]))==Q(r["value"])
    p = laboratory.examples()["policy_replay"]
    assert d.backward(**p)["policy"][0]["a"]["optimal"]==["s","t"]
    p["stages"][0]["a"][0]["transition"]=[.5,.6]
    with pytest.raises(ValueError):
        d.backward(**p)


def test_mixed_and_pure_degenerate_games_and_opposite_leader_choices():
    no_pure = d.simultaneous(**laboratory.examples()["nash_response"])
    assert not no_pure["pure"] and no_pure["mixed_witnesses"]==[
        dict(row=["1/2"]*2,column=["1/2"]*2,earned=["0","0"])]
    a = [[4,0],[0,2]]
    g = d.simultaneous(a,a,units=["u","u"])
    assert g["pure"]==[[0,0],[1,1]]
    assert g["mixed_witnesses"][0]["row"]==["1/3","2/3"]
    equal = [[0,0],[0,0]]
    ties = d.simultaneous(equal,equal,units=["u","u"])
    assert len(ties["pure"])==4 and len(ties["mixed_witnesses"])>=1
    with pytest.raises(ValueError):
        d.simultaneous([[1]],equal,units=["u","u"])
    c = d.commitment(**laboratory.examples()["follower_ties"])
    assert c["optimistic"]["leader"]==[0] and c["pessimistic"]["leader"]==[1]
    assert c["tied_response_matters"]


def test_shapley_agrees_with_all_permutations():
    rng = Random(18)
    for n in range(2,7):
        players = list("abcdefgh"[:n])
        values = [0]+[rng.randint(-8,19) for _ in range(2**n-1)]
        coalitions=[dict(members=[p for j,p in enumerate(players) if i & (1<<j)],value=v)
                    for i,v in enumerate(values)]
        r = d.shares(players,coalitions,interpretation="gain",unit="points")
        brute = [0]*n
        for order in permutations(range(n)):
            mask=0
            for i in order:
                brute[i]+=values[mask+(1<<i)]-values[mask]
                mask += 1<<i
        from math import factorial
        assert list(map(Q,r["allocation"].values()))==[Q(x,factorial(n)) for x in brute]
    opts = laboratory.examples()["coalition_split"]
    assert not d.shares(**opts)["in_core"]
    assert d.shares(**dict(opts,interpretation="cost"))["in_core"]
    opts["coalitions"][0] = opts["coalitions"][1]
    with pytest.raises(ValueError,match="Duplicate"):
        d.shares(**opts)
