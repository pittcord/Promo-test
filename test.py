
import pandas as pd
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright


# ==========================================
# НАСТРОЙКИ
# ==========================================

URL = "https://citilab.ru/newyear/"

INPUT_FILE = "test_data.xlsx"
OUTPUT_FILE = "results.xlsx"

SCREENSHOT_DIR = Path("screenshots")
SCREENSHOT_DIR.mkdir(exist_ok=True)


# ==========================================
# ЗАГРУЗКА ТЕСТОВЫХ ДАННЫХ
# ==========================================

import re
import time


def get_valid_promo(page, timeout=10000):

    promo_element = page.locator("#ny-success-code")

    promo_element.wait_for(
        state="visible",
        timeout=timeout
    )

    start = time.monotonic()
    previous_promo = ""
    stable_count = 0
    last_value = ""

    while (time.monotonic() - start) * 1000 < timeout:

        raw = promo_element.inner_text().strip()
        promo = re.sub(r"\s+", "", raw)

        last_value = raw

        # Пока проверяем формат из 6 заглавных кириллических букв
        if re.fullmatch(r"[А-ЯЁ]{6}", promo):

            if promo == previous_promo:
                stable_count += 1
            else:
                stable_count = 1

            # Значение должно повториться несколько раз
            if stable_count >= 3:
                return promo, True, ""

        else:
            stable_count = 0

        previous_promo = promo
        time.sleep(0.3)

    return last_value, False, "Промокод отсутствует или имеет неверный формат"

def load_test_data():

    df = pd.read_excel(
        INPUT_FILE,
        dtype=str,
        keep_default_na=False
    )

    required_columns = {"phone", "email"}

    if not required_columns.issubset(df.columns):
        raise ValueError(
            "В Excel должны быть колонки phone и email"
        )

    df = df.fillna("")

    return df.to_dict("records")


# ==========================================
#  ТЕСТ
# ==========================================

def run_test(page, phone, email):

    print(f"\nТест: {phone} | {email}")

    # Открываем сайт
    page.goto(URL, wait_until="domcontentloaded")

    # Открываем форму
    page.locator(".ny-tube.ny-tube--2").click()

    # Заполняем поля
    page.get_by_role(
        "textbox", name="Телефон"
    ).fill(phone)

    page.get_by_role(
        "textbox", name="E-mail"
    ).fill(email)

    # Согласия
    page.locator(
        "#ny-agree-label .ny-modal__box"
    ).click()

    page.locator(
        "#ny-news-label .ny-modal__box"
    ).click()

    # Проверяем галочки
    assert page.locator("#ny-agree").is_checked()
    assert page.locator("#ny-news").is_checked()

    # Отправляем форму
    page.get_by_role(
        "button", name="Получить подарок"
    ).click()

    # Ждём подарок
    prize = page.locator("#ny-success-prize")

    prize.wait_for(
        state="visible",
        timeout=15000
    )

    promo, promo_valid, promo_error = get_valid_promo(page)

    gift = page.locator("#ny-success-prize").inner_text().strip()

    if not gift:
        gift_error = "Не удалось получить описание подарка"
    else:
        gift_error = ""

    if promo_valid and not gift_error:

        status = "SUCCESS"
        error = ""

    else:

        status = "INVALID_RESULT"
        error = "; ".join(
            message for message in [gift_error, promo_error]
            if message
        )

    print("Подарок:", gift)
    print("Промокод:", promo)
    print("Статус:", status)

    return {
        "phone": phone,
        "email": email,
        "gift": gift,
        "promo": promo,
        "status": status,
        "error": error
    }




# ==========================================
# СОХРАНЕНИЕ РЕЗУЛЬТАТОВ
# ==========================================

def save_results(results):

    df = pd.DataFrame(results)

    df.to_excel(
        OUTPUT_FILE,
        index=False
    )


# ==========================================
# ОСНОВНАЯ ПРОГРАММА
# ==========================================

def main():

    test_data = load_test_data()

    print("Загружено тестов:", len(test_data))

    results = []

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=False
        )

        page = browser.new_page()

        for index, data in enumerate(test_data, start=1):

            phone = data["phone"].strip()
            email = data["email"].strip()

            print(f"\n{'=' * 40}")
            print(f"ТЕСТ №{index} ИЗ {len(test_data)}")

            # Проверка входных данных
            if not phone or not email:

                result = {
                    "phone": phone,
                    "email": email,
                    "gift": "",
                    "promo": "",
                    "status": "SKIPPED",
                    "error": "Не заполнен телефон или email"
                }

            else:

                try:

                    result = run_test(
                        page,
                        phone,
                        email
                    )

                except Exception as e:

                    print("ОШИБКА:", e)

                    screenshot = (
                        SCREENSHOT_DIR /
                        f"error_{index}.png"
                    )

                    try:
                        page.screenshot(
                            path=str(screenshot),
                            full_page=True
                        )
                    except Exception:
                        pass

                    result = {
                        "phone": phone,
                        "email": email,
                        "gift": "",
                        "promo": "",
                        "status": "ERROR",
                        "error": str(e)
                    }

            result["test_number"] = index
            result["timestamp"] = datetime.now()

            results.append(result)

            # Сохраняем после каждого теста
            save_results(results)

            print("Статус:", result["status"])

        browser.close()

    # Итоговая статистика
    successful = sum(
        r["status"] == "SUCCESS"
        for r in results
    )

    failed = sum(
        r["status"] == "ERROR"
        for r in results
    )

    skipped = sum(
        r["status"] == "SKIPPED"
        for r in results
    )

    print("\n" + "=" * 40)
    print("ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("Всего:", len(results))
    print("Успешно:", successful)
    print("Ошибок:", failed)
    print("Пропущено:", skipped)
    print("Результаты:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
