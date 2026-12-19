# Obowiązki domowe

Integracja Home Assistant z obowiązkami domowymi dla dzieci, punktami i nagrodami. Dodaje panel **Obowiązki** w bocznym menu. Wszystkie dane zostają w Twoim Home Assistant.

## Instalacja

Wymaga Home Assistant 2026.10 lub nowszego.

### Ręcznie

1. Skopiuj folder `custom_components/obowiazki_domowe` do folderu `custom_components` w konfiguracji Home Assistant (obok pliku `configuration.yaml`).
2. Uruchom Home Assistant ponownie.
3. Wejdź w **Ustawienia → Urządzenia oraz usługi → Dodaj integrację** i wybierz **Obowiązki domowe**.

### Przez HACS

1. W HACS otwórz menu z trzema kropkami i wybierz **Niestandardowe repozytoria**.
2. Wklej `https://github.com/hamciuch/obowiazki-domowe-ha`, wybierz typ **Integracja** i dodaj.
3. Znajdź na liście **Obowiązki domowe**, pobierz i uruchom Home Assistant ponownie.
4. Wejdź w **Ustawienia → Urządzenia oraz usługi → Dodaj integrację** i wybierz **Obowiązki domowe**.

## Pierwsze kroki

1. W zakładce **Dzieci** dodaj dzieci i ich wiek. Możesz przypisać dziecku jego konto w Home Assistant.
2. W zakładce **Zadania** dodaj obowiązki: codzienne, w wybrane dni tygodnia albo jednorazowe.
3. W zakładce **Nagrody** dodaj nagrody i ich koszt, na przykład 50 pkt za 10 zł albo 20 pkt za 30 minut przed ekranem.

## Zasady

- Dziecko zgłasza wykonanie zadania, a punkty dostaje po zatwierdzeniu przez rodzica. Zatwierdzanie można wyłączyć dla wybranych zadań.
- O północy za niewykonane zadania odejmowana jest ustawiona liczba punktów. Saldo nie spada poniżej zera, chyba że włączysz to w ustawieniach.
- Zadanie zgłoszone przed północą czeka na decyzję i nie powoduje kary. Jeśli odrzucisz je po terminie, liczy się jako niewykonane.
- Zadanie wspólne robi jedno dziecko. Jeśli nikt go nie zrobi, punkty tracą wszystkie przypisane dzieci.
- Zadanie jednorazowe bez terminu nigdy nie odejmuje punktów.
- Jeśli Home Assistant był wyłączony przez całe dni, te dni nie powodują kar.
- Prośba o nagrodę od razu rezerwuje punkty. Po odmowie punkty wracają.
- Integracja liczy kieszonkowe i minuty, ale nie przelewa pieniędzy i nie blokuje telefonu.

## Kto co widzi

| Konto | Uprawnienia |
| --- | --- |
| Administrator Home Assistant | Rodzic: zarządza wszystkim i zatwierdza |
| Zwykłe konto przypisane do dziecka | Widzi i obsługuje tylko siebie |
| Zwykłe konto bez przypisania, np. wspólny tablet | Widzi wszystkie dzieci, zgłasza zadania i prosi o nagrody |

To dotyczy panelu. Sensory, jak wszystkie encje w Home Assistant, są widoczne dla każdego zalogowanego użytkownika.

## Encje

Każde dziecko ma urządzenie z sensorami: punkty, kieszonkowe, czas przed ekranem i liczba zadań do zrobienia. Wspólny sensor pokazuje, ile spraw czeka na rodzica.

## Automatyzacje

Dostępne akcje: `obowiazki_domowe.add_points`, `complete_chore`, `pay_money` i `use_screen_time`. Dziecko i zadanie podaje się po nazwie.

Przy każdej zmianie integracja wysyła zdarzenie `obowiazki_domowe_event` z polami `type`, `child`, `name`, `points` i `balance`. Przykład powiadomienia dla rodzica (zmień nazwę telefonu na swoją):

```yaml
alias: Dziecko zgłosiło zadanie
triggers:
  - trigger: event
    event_type: obowiazki_domowe_event
    event_data:
      type: chore_claimed
actions:
  - action: notify.mobile_app_telefon_rodzica
    data:
      title: "{{ trigger.event.data.child }}"
      message: "Do sprawdzenia: {{ trigger.event.data.name }}"
```

Typy zdarzeń: `chore_claimed`, `chore_approved`, `chore_rejected`, `chore_missed`, `reward_requested`, `reward_approved`, `reward_rejected`, `points_adjusted`, `money_paid`, `screen_time_used`.

## Dane

Dane są w pliku `.storage/obowiazki_domowe` i trafiają do kopii zapasowych Home Assistant. **Usunięcie integracji usuwa też dzieci, punkty i historię.**

## Testy

Na Linuksie lub w WSL, z Pythonem 3.14:

```sh
pip install pytest-homeassistant-custom-component==0.13.375 home-assistant-frontend==20260930.5
python -m pytest
```
