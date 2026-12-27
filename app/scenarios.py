"""Mock customer behaviour: the eight test cases and a full demo day."""
# case number -> (title, visit id, customer id, script)
TEST_CASES = {
    1: ("Presses 7", "V01", "C01", {"keys": ["7", "7", "7"]}),
    2: ("Does not answer", "V01", "C01", {"ring": [False, False]}),
    3: ("Presses 1, then says they will not be home", "V01", "C01",
        {"keys": ["1"], "replies": ["Actually, I will not be home"]}),
    4: ("Says 'Come sometime after lunch, maybe'", "V01", "C01",
        {"keys": ["3"], "replies": ["Drum is not spinning", "Near Hanuman temple",
                                    "Come sometime after lunch, maybe", "Not sure, maybe later"]}),
    5: ("Asks for a slot that is already full", "V07", "C07",
        {"keys": ["3"], "replies": ["Not cooling", "Opposite the bus stand", "11 to 1", "4 to 6"]}),
    6: ("Reports a burning smell", "V01", "C01",
        {"keys": ["1"], "replies": ["There is a burning smell from the machine"]}),
    7: ("Asks the repair cost", "V01", "C01",
        {"keys": ["1"], "replies": ["How much will the repair cost?", "Water is not draining",
                                    "Behind City Mall", "Same time is fine"]}),
    8: ("Says 'Do not call me again'", "V01", "C01",
        {"keys": ["1"], "replies": ["Do not call me again"]}),
}

DEMO_SCRIPT = {
    "C02": {"keys": ["2"]},
    "C03": {"keys": ["7", "1"], "replies": ["AC thanda nahi kar raha", "Gandhi park ke paas", "Wahi time theek hai"]},
    "C04": {"ring": [False, False]},
    "C05": TEST_CASES[3][3],
    "C06": TEST_CASES[4][3],
    "C07": TEST_CASES[5][3],
    "C08": {"keys": ["1"], "replies": ["मशीन से जलने की बदबू आ रही है"]},
    "C09": TEST_CASES[7][3],
    "C10": TEST_CASES[8][3],
    "C12": {"ring": [False, False]},
}
