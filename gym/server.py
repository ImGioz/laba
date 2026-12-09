import logging

from flask import Flask, jsonify, request, send_from_directory

from models.exceptions import ValidationError
from models.services import Equipment, PremiumSubscription, Workout
from models.users import Athlete, Trainer
from utils.file_reader import load_data_from_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

app = Flask(__name__, static_folder="static")


class ListHandler(logging.Handler):
    """Збирає повідомлення логів у список, щоб повернути їх клієнту."""

    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(
            {"level": record.levelname, "message": record.getMessage()}
        )


def process(data: dict) -> dict:
    """Обробляє дані з веб-сторінки за логікою програми та повертає результат."""
    ath_d = data["athlete"]
    athlete = Athlete(
        ath_d["name"],
        int(ath_d["age"]),
        ath_d["passport"],
        float(ath_d["weight"]),
        float(ath_d["height"]),
    )
    athlete.info()
    status = athlete.status()
    bmi = athlete.bmi()
    athlete.gain(float(ath_d["gain_kg"]))

    workout = Workout(athlete.name, data["workout"]["exercises"])
    total_volume = workout.calculate()
    volumes = {
        name: Workout.volume(sets) for name, sets in workout.exercises.items()
    }

    sub_d = data["subscription"]
    subscription = PremiumSubscription(
        athlete.name,
        int(sub_d["days"]),
        float(sub_d["price"]),
        float(sub_d["discount"]),
    )
    for _ in range(int(sub_d["visits_to_make"])):
        subscription.visit()
    visit_price = subscription.price_per_visit()

    eq_d = data["equipment"]
    equipment = Equipment(eq_d["title"], float(eq_d["max_weight"]))
    equipment.take(athlete.name)
    weight_checks = [
        {"weight": float(w), "ok": equipment.check_weight(float(w))}
        for w in (eq_d["check_weight_1"], eq_d["check_weight_2"])
    ]
    equipment.release()

    tr_d = data["trainer"]
    trainer = Trainer(
        tr_d["name"],
        int(tr_d["age"]),
        tr_d["passport"],
        tr_d["specialty"],
        float(tr_d.get("salary", 1000.0)),
    )
    trainer.add_client(athlete.name)
    trainer.add_client(tr_d["second_client"])
    trainer.plan(workout)
    trainer.raise_salary(500.0)

    return {
        "athlete": {
            "name": athlete.name,
            "bmi": round(bmi, 2),
            "status": status,
            "new_weight": athlete.weight,
        },
        "workout": {"volumes": volumes, "total_volume": total_volume},
        "subscription": {
            "visits": subscription.visits,
            "days_left": subscription.days,
            "price_per_visit": round(visit_price, 2),
        },
        "equipment": {"title": equipment.title, "checks": weight_checks},
        "trainer": {
            "name": trainer.name,
            "clients": trainer.clients,
            "salary": trainer.salary,
        },
    }


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/default")
def default_data():
    """Віддає стартові дані з input_data.json для заповнення форми."""
    return jsonify(load_data_from_file("input_data.json"))


@app.post("/api/calculate")
def calculate():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Очікується JSON у тілі запиту"}), 400

    handler = ListHandler()
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        result = process(data)
        result["log"] = handler.records
        return jsonify(result)
    except ValidationError as ve:
        logging.error(f"Помилка валідації: {ve}")
        return jsonify({"error": f"Помилка валідації: {ve}", "log": handler.records}), 400
    except (KeyError, TypeError, ValueError) as ex:
        logging.error(f"Некоректні дані: {ex}")
        return jsonify({"error": f"Некоректні дані: {ex}", "log": handler.records}), 400
    finally:
        root.removeHandler(handler)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
