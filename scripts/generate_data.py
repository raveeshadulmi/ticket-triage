"""Create the synthetic tickets. Every name, number and address is made up."""
import csv
import pathlib
import random

FIRST = ["Nimal", "Kavindi", "Tharindu", "Ishara", "Fathima", "Suresh", "Dilani", "Ruwan", "Priya", "Ashan"]
LAST = ["Perera", "Silva", "Fernando", "Jayasinghe", "Rizwan", "Kumar", "Bandara", "Wijesekara"]

# Many hand-written complaints for each team. {t} is a time, {p} a place.
COMPLAINTS = {
    "billing": [
        "I was charged twice for my monthly plan {t}", "My bill is much higher than usual and I want to know why",
        "I paid my bill {t} but the payment is still showing as outstanding",
        "There is a roaming charge on my invoice but I never left the country",
        "Please refund the extra amount taken from my card {t}",
        "I was promised a discount but the invoice shows the full price",
        "A late payment fee was added although I paid on time", "I need a copy of my last three invoices",
        "Money was deducted from my prepaid balance for a service I never activated",
        "The tax amount on my bill looks wrong", "My reload payment went through but the balance was not added",
        "I cancelled a value added service and I am still being charged for it",
        "Why was my credit limit charge added to this month's bill",
        "The auto payment took the wrong amount from my bank {t}",
        "I want to dispute a charge for international calls on my bill",
        "My package price went up on the invoice without any notice",
        "I was billed for a data package that I did not buy",
        "Please send me a detailed bill with every charge explained",
        "I want a refund because the payment was taken twice",
        "My invoice has not arrived this month",
        "The outstanding balance on my bill is wrong {t}",
        "Can I pay this bill in two instalments",
        "I was charged for calls that I never made",
        "My reload of 500 rupees is missing from my balance",
        "The refund you promised has not reached my bank account",
        "Please correct the charges on my last bill",
        "I paid through the bank app and the payment failed but the money was deducted",
        "The monthly rental on my invoice increased {t}"],
    "broadband": [
        "My home fibre connection has been down {t}", "The router shows a red light and there is no internet at home",
        "Home wifi keeps disconnecting every few minutes", "Fibre internet speed is very slow in the evenings",
        "The technician did not come to install my broadband line {t}",
        "I moved house and need my broadband connection relocated to {p}",
        "The router restarts by itself and the wifi drops", "Our fibre cable was cut by road works near {p}",
        "I cannot reach the internet on any laptop through the home router",
        "Broadband speed test shows 5 Mbps on a 100 Mbps fibre package",
        "The wifi signal from the router does not reach the bedrooms",
        "I need help changing the wifi password on my home router",
        "The new broadband router was delivered but the fibre line is not active",
        "Online games lag badly on my home broadband line",
        "Our office fibre line has been unstable {t}", "The broadband modem has no link light since the storm",
        "Our home internet has not worked {t}",
        "The fibre router keeps losing the internet connection",
        "I ordered a new fibre connection and nobody has come to install it",
        "The wifi at home is slow on every device",
        "The technician left without fixing my fibre line",
        "The router will not connect to the broadband service",
        "Please upgrade my home broadband package to a faster speed",
        "The internet at home stops every night",
        "My wifi router is broken and I need a technician visit",
        "There is a fault on the fibre line to my house in {p}",
        "Video streaming buffers all the time on our home wifi",
        "The broadband installation at my new house is delayed"],
    "device_support": [
        "The phone I bought from your shop does not turn on", "My new handset battery drains within two hours",
        "The screen of my phone went black {t}", "I want to claim warranty for the handset I purchased {t}",
        "The phone overheats while charging", "The touch screen on my new phone stopped responding",
        "My smartphone camera is blurry since the software update",
        "The charger that came with the phone is not working",
        "My handset speaker makes a crackling sound", "I need the repair status of the phone I handed over {t}",
        "The phone keeps freezing after the latest software update",
        "The handset I received is a different colour from the one I ordered",
        "The smart watch I bought will not pair with my phone",
        "The power button on my handset is stuck", "The phone storage is full and the handset is very slow",
        "The replacement handset under warranty has a cracked screen",
        "The handset I bought {t} will not charge",
        "My phone battery is swollen and it is still under warranty",
        "I want to return a faulty handset to the shop",
        "The phone restarts by itself several times a day",
        "The microphone on my new handset does not work",
        "The repair centre has had my phone for a month",
        "My phone screen flickers after the update",
        "I need a new charger for the handset I bought from you",
        "The warranty claim for my phone was refused",
        "The camera on the handset I bought is broken",
        "My new phone gets very hot and the battery runs out",
        "The buttons on my handset stopped working {t}"],
    "mobile_network": [
        "There is no mobile signal in {p} {t}", "Calls drop after a few seconds when I am in {p}",
        "Mobile data is very slow in {p} even with full signal", "I cannot make or receive calls {t}",
        "4G coverage disappeared in our area {t}", "Voice calls have an echo and people cannot hear me",
        "My phone shows emergency calls only in {p}", "5G is not available in {p} although the coverage map shows it",
        "Mobile data stops working when I travel through {p}", "Text messages arrive hours late {t}",
        "There is no network coverage inside our building in {p}", "The signal keeps switching between 3G and 4G in {p}",
        "All calls from {p} fail with a network busy tone", "Mobile internet has been down across {p} {t}",
        "The mobile tower near {p} seems to be out of service", "I get no signal on the train to {p}",
        "My calls keep dropping {t}",
        "There is very weak signal at my home in {p}",
        "I cannot use mobile data in {p}",
        "Nobody can call me because there is no coverage in {p}",
        "The 4G signal is poor {t}",
        "My phone has full signal but the calls do not connect",
        "Mobile data speed is terrible in {p}",
        "I cannot send text messages {t}",
        "The network in {p} goes down every evening",
        "Call quality is very bad in {p}",
        "The mobile signal disappears when I go indoors",
        "There was a network outage in {p} {t}"],
    "sim_account": [
        "I lost my SIM card and need a replacement SIM", "Please block my SIM because my phone was stolen {t}",
        "I cannot log in to the self care app with my account", "I want to transfer my number to this SIM card",
        "My new SIM card is not activated yet", "I need to update the registered address on my account",
        "I want to change the ownership of my number to my wife", "The PUK code is needed because my SIM is locked",
        "I want to switch to an eSIM", "My account shows the wrong registered name",
        "The app says my account is suspended and I cannot log in", "I want to port my number from another operator",
        "I forgot the password for my online account", "My SIM registration was rejected {t}",
        "I want to close my account and deactivate the SIM", "Someone registered another SIM under my identity",
        "My SIM card stopped being recognised and I need a new SIM",
        "How do I activate the new SIM I received {t}",
        "I want to register this SIM under my own name",
        "The self care app does not accept my password",
        "Please unlock my SIM because I entered the wrong PIN",
        "I need to change the email address on my account",
        "I want to keep my number and move it to an eSIM",
        "My number was deactivated and I want it back",
        "I did not receive the verification code to log in to my account",
        "Please replace my damaged SIM card",
        "My online account is locked {t}",
        "I want to transfer the ownership of this SIM to my son"],
}
TIMES = ["since yesterday", "last week", "on Monday", "for three days", "this morning", "since the weekend"]
PLACES = ["Kandy", "Galle", "Kurunegala", "Jaffna", "Matara", "Negombo", "Badulla"]
OPENERS = ["Hello, {n} here.", "Hi, my name is {n}.", "This is {n}.", "Good morning.", "Dear team,", ""]
CLOSERS = ["You can reach me on {ph}.", "My NIC is {nic}.", "My email is {em}.", "Account number {ac}.",
           "I live at No. {h}, Lotus Road.", "Please fix this soon.", "This is very frustrating.", ""]


def ticket(rng, number, team, index):
    first, last = rng.choice(FIRST), rng.choice(LAST)
    # 000 blocks and example.com keep the contact details clearly fake.
    values = dict(n=first + " " + last, t=rng.choice(TIMES), p=rng.choice(PLACES),
                  ph="070 000 %04d" % rng.randint(0, 9999), nic="%09dV" % rng.randint(0, 999999),
                  em="%s.%s@example.com" % (first.lower(), last.lower()),
                  ac="ACC-%06d" % rng.randint(0, 999999), h=rng.randint(1, 200))
    body = COMPLAINTS[team][index] + "."
    parts = [rng.choice(OPENERS), body, rng.choice(CLOSERS)]
    text = " ".join(p for p in parts if p).format(**values)
    return ["T%04d" % number, values["n"], text, team, "%s-%02d" % (team, index)]


if __name__ == "__main__":
    rng = random.Random(7)
    rows = [(team, i) for team in COMPLAINTS for i in range(len(COMPLAINTS[team])) for _ in range(10)]
    rng.shuffle(rows)
    out = pathlib.Path(__file__).parents[1] / "data" / "tickets.csv"
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticket_id", "customer_name", "text", "team", "template_id"])
        w.writerows(ticket(rng, n, team, i) for n, (team, i) in enumerate(rows, 1))
    print("wrote", len(rows), "tickets to", out)
