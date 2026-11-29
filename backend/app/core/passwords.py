MIN_LEN, MAX_LEN = 10, 128
COMMON = {
    "1234567890", "12345678910", "0123456789", "0987654321", "1111111111", "0000000000", "qwertyuiop", "qwerty12345",
    "qwerty123456", "password123", "password1234", "passw0rd123", "1q2w3e4r5t", "1qaz2wsx3edc", "q1w2e3r4t5", "iloveyou123",
    "administrator", "welcome1234", "йцукенгшщз", "пароль12345", "парольпароль", "qazwsxedcrfv", "asdfghjkl1", "zxcvbnm123",
    "abcdefghij", "abc1234567", "letmein1234", "football123", "kazakhstan", "kazakhstan1", "astana2024", "almaty2024", "87071234567",
}


def problem_with(password: str, email: str = "") -> str | None:
    p = password.lower()
    if len(password) < MIN_LEN:
        return f"Пароль не короче {MIN_LEN} символов"
    if len(password) > MAX_LEN:
        return f"Пароль не длиннее {MAX_LEN} символов"
    if p in COMMON or len(set(p)) < 4:
        return "Этот пароль слишком простой"
    if email and (p == email.lower() or p == email.split("@")[0].lower()):
        return "Пароль не должен совпадать с email"
    return None
