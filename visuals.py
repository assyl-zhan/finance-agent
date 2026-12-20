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