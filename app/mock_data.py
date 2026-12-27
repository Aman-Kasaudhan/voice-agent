"""Mock data only. Phone numbers are deliberately not real."""
TECHNICIANS = [("T1", "Ravi"), ("T2", "Imran"), ("T3", "Suresh")]

_NAMES = ["Asha Verma", "Bharat Singh", "Chitra Rao", "Deepak Gupta", "Esha Khan",
          "Farhan Ali", "Gita Mishra", "Harish Yadav", "Isha Jain", "Javed Ansari",
          "Kavita Das", "Lalit Kumar", "Meena Pandey", "Nitin Shah"]
CUSTOMERS = [(f"C{i:02d}", name, f"+91-00000-000{i:02d}") for i, name in enumerate(_NAMES, 1)]

# visit id, customer id, appliance, technician, slot  (09-11 and 11-13 start full)
VISITS = [
    ("V01", "C01", "Washing machine", "T1", "09-11"), ("V02", "C02", "Refrigerator", "T2", "09-11"),
    ("V03", "C03", "AC", "T3", "09-11"),              ("V04", "C04", "Microwave", "T1", "11-13"),
    ("V05", "C05", "Geyser", "T2", "11-13"),          ("V06", "C06", "AC", "T3", "11-13"),
    ("V07", "C07", "Refrigerator", "T1", "14-16"),    ("V08", "C08", "Washing machine", "T2", "14-16"),
    ("V09", "C09", "AC", "T1", "16-18"),              ("V10", "C10", "Geyser", "T2", "16-18"),
]
# waiting list id, customer id, appliance, preferred slot (in priority order)
WAITING_LIST = [("W1", "C11", "AC", "09-11"), ("W2", "C12", "Microwave", "14-16"),
                ("W3", "C13", "Washing machine", "16-18"), ("W4", "C14", "Refrigerator", "14-16")]
