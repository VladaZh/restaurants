import argparse
import math
import urllib.error
import urllib.request
from collections import Counter

Z_95 = 1.96


def parse_weights(text: str) -> dict:
    weights = {}
    for part in text.split(","):
        name, _, value = part.partition("=")
        weights[name.strip()] = float(value)
    total = sum(weights.values())
    return {name: value / total for name, value in weights.items()}


def request_once(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"Connection": "close"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
            return resp.headers.get("X-App-Version") or "unknown", resp.headers.get("X-Served-By") or "?", None
    except urllib.error.HTTPError as e:
        return None, None, f"HTTP {e.code}"
    except Exception as e:
        return None, None, type(e).__name__


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--url", required=True, help="адрес Gateway, например http://localhost:8888")
    ap.add_argument("--n", type=int, default=200, help="число запросов")
    ap.add_argument("--weights", default="v1=90,v2=10", help="ожидаемые веса")
    ap.add_argument("--timeout", type=float, default=5.0)
    args = ap.parse_args()

    expected = parse_weights(args.weights)
    url = args.url.rstrip("/") + args.path

    counts, pods, errors = Counter(), Counter(), Counter()
    for i in range(args.n):
        version, pod, err = request_once(url, args.timeout)
        if err:
            errors[err] += 1
        else:
            counts[version] += 1
            pods[(version, pod)] += 1
        if not args.markdown and (i + 1) % 50 == 0:
            print(f"  отправлено {i + 1}/{args.n}", flush=True)

    ok = sum(counts.values())
    if ok == 0:
        raise SystemExit(f"Нет ни одного успешного ответа от {url}. Проверьте port-forward и маршрут.")

    versions = sorted(set(expected) | set(counts))
    rows, all_within = [], True
    for v in versions:
        p = expected.get(v, 0.0)
        got = counts.get(v, 0)
        exp_count = p * ok
        sd = math.sqrt(ok * p * (1 - p))
        lo, hi = max(0.0, exp_count - Z_95 * sd), exp_count + Z_95 * sd
        within = (lo <= got <= hi) if p > 0 else got == 0
        all_within &= within
        rows.append((v, got, got / ok, p, exp_count, got / ok - p, lo, hi, within))

    sent = args.n
    err_total = sum(errors.values())
    weights_text = "/".join(f"{round(expected[v] * 100)}" for v in sorted(expected))
    actual_text = "/".join(f"{round(counts.get(v, 0) / ok * 100, 1)}" for v in sorted(expected))

    if args.markdown:
        print(f"**Отправлено запросов:** {sent}, успешных ответов: {ok}, ошибок: {err_total}\n")
        print("| Версия | Ответов | Доля | Ожидалось (вес) | Ожидаемое число ответов | Отклонение, п.п. | Допустимый диапазон (95%) | В норме |")
        print("|---|---|---|---|---|---|---|---|")
        for v, got, share, p, exp_count, dev, lo, hi, within in rows:
            print(f"| {v} | {got} | {share * 100:.1f}% | {p * 100:.0f}% | {exp_count:.0f} | {dev * 100:+.1f} | {lo:.0f}-{hi:.0f} | {'да' if within else 'нет'} |")
        print()
        if pods:
            print("Распределение по подам:\n")
            print("| Версия | Под | Ответов |")
            print("|---|---|---|")
            for (v, pod), n in sorted(pods.items()):
                print(f"| {v} | {pod} | {n} |")
            print()
        if errors:
            print("Ошибки: " + ", ".join(f"{k}: {n}" for k, n in sorted(errors.items())) + "\n")
    else:
        print(f"\nЗапрос: GET {url}, отправлено {sent}, успешных {ok}, ошибок {err_total}")
        print(f"{'версия':<8}{'ответов':>8}{'доля':>9}{'ожидалось':>11}{'ожид. число':>13}{'откл., п.п.':>13}   диапазон 95%   в норме")
        for v, got, share, p, exp_count, dev, lo, hi, within in rows:
            print(f"{v:<8}{got:>8}{share * 100:>8.1f}%{p * 100:>10.0f}%{exp_count:>13.0f}{dev * 100:>+13.1f}   {lo:>5.0f}-{hi:<5.0f}      {'да' if within else 'НЕТ'}")
        if pods:
            print("\nПоды:")
            for (v, pod), n in sorted(pods.items()):
                print(f"  {v:<6} {pod}  {n}")
        if errors:
            print("\nОшибки:", ", ".join(f"{k}: {n}" for k, n in sorted(errors.items())))

    if all_within:
        verdict = (f"Фактическое распределение {actual_text} (v1/v2) соответствует заданным весам {weights_text}: "
                   f"число ответов каждой версии укладывается в допустимый диапазон для {ok} запросов (95%).")
    else:
        verdict = (f"Фактическое распределение {actual_text} (v1/v2) НЕ соответствует заданным весам {weights_text}: "
                   f"число ответов вышло за допустимый диапазон для {ok} запросов. Проверьте маршрут и веса.")
    if args.markdown:
        print(f"**Вывод.** {verdict}")
    else:
        print(f"\nВывод: {verdict}")


if __name__ == "__main__":
    main()
