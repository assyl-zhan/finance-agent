import io
from matplotlib.figure import Figure



def total_period_bar_chart(x, y, granularity):

    fig = Figure(figsize=(8, 4))
    ax = fig.subplots()

    ax.bar(x, y, edgecolor="black", width=0.6)
    ax.set_title(f"Spending by {granularity}")
    ax.set_ylabel("KZT")
    ax.tick_params(axis="x", labelrotation=45.0)

    image = io.BytesIO()
    fig.savefig(image, format="png", dpi=150, bbox_inches="tight")
    return image.getvalue()


def purpose_pie(rows, top=6):

    labels = [row["purpose"] for row in rows[:top]]
    values = [float(row["sum_value"]) for row in rows[:top]]

    fig = Figure(figsize=(9, 5))
    ax = fig.subplots()

    pieces = ax.pie(values, autopct="%1.0f%%", startangle=90)
    ax.legend(pieces.wedges, labels, loc="center left", bbox_to_anchor=(1, 0.5))
    ax.set_title("Spendings by purposes", loc="center")

    image = io.BytesIO()
    fig.savefig(image, format="png", dpi=150, bbox_inches="tight")
    return image.getvalue()


def weekday_bar(rows):

    labels = ["Mon", "Tues", "Wed", "Thurs", "Fri", "Sat", "Sun"]
    days = {row["weekday"]: row for row in rows}

    def column(key):
        return [float(days[day][key] or 0) if day in days else 0 for day in range(1, 8)]

    values_sp = column("spendings")
    values_inc = column("income")
    values_avg = column("average")
    values_n = column("n")

    fig = Figure(figsize=(10, 7), layout="constrained")
    ax = fig.subplots(2, 2, squeeze=False)

    ax[0, 0].bar(labels, values_sp, color="#C8553D", edgecolor="black", width=0.6)
    ax[0, 0].set_title("Spendings by weekdays", loc="center")
    ax[0, 0].set_ylabel("KZT")

    ax[0, 1].bar(labels, values_inc, color="#6A994E", edgecolor="black", width=0.6)
    ax[0, 1].set_title("Income by weekdays", loc="center")
    ax[0, 1].set_ylabel("KZT")

    ax[1, 0].bar(labels, values_avg, color="#4C78A8", edgecolor="white", width=0.6)
    ax[1, 0].set_title("Average spending by weekdays", loc="center")
    ax[1, 0].set_ylabel("KZT")

    ax[1, 1].bar(labels, values_n, color="#8D8D8D", edgecolor="black", width=0.6)
    ax[1, 1].set_title("Transactions by weekdays", loc="center")
    


    image = io.BytesIO()
    fig.savefig(image, format="png", dpi=150, bbox_inches="tight")
    return image.getvalue()