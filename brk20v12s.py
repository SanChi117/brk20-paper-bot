#!/usr/bin/env python3
# V1.2 СИЛА — слот 10: та же V1.2 (brk20v12.py), но «лёгкие» пробои пропускаются: цена за 6 ч прошла больше,
# чем оплачено чистым потоком агрессивных покупок/продаж (тонкий ордер-флоу, силы не хватает). Порог 1.07 —
# верхняя треть сделок выборки разработки. Исследование: p2/mood.py (G2) и p2/v12_ease.py (E1), ветка mme/label-study.
# Отдельный бумажный счёт 1000$, ордеров нет.
import brk20v12 as B
from slotlib import Slot

B.EASE_MAX = 1.07
B.ENGINE = 'v1.2-strength-1'
B.SLOT = Slot('slot10', 'V1.2 СИЛА', B.DIR, eq0=1000.0, risk=B.RISK, engine=B.ENGINE)

if __name__ == '__main__':
    B.main()
