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

Przy dzieciach, zadaniach i nagrodach możesz wybrać emoji z palety albo wpisać własne.

Aktualne punkty, kieszonkowe i minuty każdego dziecka są w zakładce **Punkty i salda**.

Zakładka **Dziennik** pokazuje dzień po dniu, co, kto i kiedy zrobił: godzinę zgłoszenia, godzinę zatwierdzenia i konto, które zatwierdziło. Można wybrać jedno dziecko, a także zobaczyć zadania niezrobione albo wszystkie zmiany punktów i nagród. Integracja przechowuje 3000 ostatnich wpisów.

## Zasady

- Dziecko zgłasza wykonanie zadania, a punkty dostaje po zatwierdzeniu przez rodzica. Zatwierdzanie można wyłączyć dla wybranych zadań.
- Punkty są odejmowane o północy tylko w zadaniu z zaznaczonym **Odejmuj punkty o północy, jeśli zadanie nie zostanie zrobione**. Wtedy za niewykonane zadanie znika ustawiona liczba punktów. Bez zaznaczenia nic nie jest odejmowane. Saldo nie spada poniżej zera, chyba że włączysz to w ustawieniach.
- Zadanie zgłoszone przed północą czeka na decyzję i nie powoduje kary. Jeśli odrzucisz je po terminie, liczy się jako niewykonane.
- W zadaniu z odejmowaniem możesz też włączyć **Odejmuj też za zgłoszone, ale jeszcze niezatwierdzone**. Wtedy punkty znikają o północy, a po późniejszym zatwierdzeniu wracają i dochodzą punkty za wykonanie.
- Jeśli dziecko zrobiło zadanie, ale go nie zgłosiło, kliknij **Jednak zrobione** na liście niezrobionych w zakładce **Do zatwierdzenia**. Odjęte punkty wrócą. Masz na to 7 dni.
- Zadanie przypisane kilkorgu dzieciom pokazuje się raz, w części **Wspólne zadania**. Przy zgłoszeniu wybiera się, kto je zrobił: jedno dziecko albo kilkoro razem. Przycisk **Zrobione wspólnie** od razu zgłasza wszystkie przypisane dzieci.
- Jedno dziecko dostaje pełne punkty. Gdy dzieci robią zadanie razem, każde dostaje 75% punktów, zaokrąglone do całości (10 pkt to po 8 pkt).
- Jeśli nikt nie zrobi zadania wspólnego, punkty tracą wszystkie przypisane dzieci.
- Jeśli każde dziecko ma zrobić to samo u siebie, na przykład pościelić łóżko, zaznacz w zadaniu **Każde dziecko robi to zadanie osobno**.
- Zadanie może mieć porę dnia: **rano** (domyślnie do 12:00), **wieczorem** (domyślnie od 17:00) albo obie. Ścielenie łóżka ustaw na rano, a mycie zębów na rano i wieczorem: pojawi się wtedy dwa razy dziennie, a każda pora jest osobno zgłaszana, punktowana i rozliczana o północy. Dziecko zgłosi zadanie tylko w jego porze, a w panelu zadania są podzielone na rano, w ciągu dnia i wieczorem. Rodzic może zgłosić je o każdej porze. Godziny zmienisz w zakładce **Ustawienia**. Zadanie bez pory dnia jest raz dziennie, o dowolnej porze.
- Zadanie jednorazowe bez terminu nigdy nie odejmuje punktów.
- Jeśli Home Assistant był wyłączony przez całe dni, te dni nie powodują kar.
- Prośba o nagrodę od razu rezerwuje punkty. Po odmowie punkty wracają.
- Integracja liczy kieszonkowe i minuty, ale nie przelewa pieniędzy i nie blokuje telefonu.

## Kto co widzi

| Konto | Uprawnienia |
| --- | --- |
| Administrator Home Assistant | Rodzic: zarządza wszystkim i zatwierdza |
| Zwykłe konto przypisane do dziecka | Widzi tylko siebie. Zadanie wspólne może zgłosić za siebie albo razem z innymi |
| Zwykłe konto bez przypisania, np. wspólny tablet | Widzi wszystkie dzieci, zgłasza zadania i prosi o nagrody |

To dotyczy panelu. Sensory, jak wszystkie encje w Home Assistant, są widoczne dla każdego zalogowanego użytkownika.

## Encje

Każde dziecko ma urządzenie z sensorami: punkty, kieszonkowe, czas przed ekranem i liczba zadań do zrobienia. Wspólny sensor pokazuje, ile spraw czeka na rodzica.

## Automatyzacje

Dostępne akcje: `obowiazki_domowe.add_points`, `complete_chore`, `pay_money` i `use_screen_time`. Dziecko i zadanie podaje się po nazwie. W `complete_chore` można podać listę dzieci, które robiły zadanie razem, oraz porę dnia (`morning` albo `evening`); bez niej wybierana jest pora, która teraz trwa.

Przy każdej zmianie integracja wysyła zdarzenie `obowiazki_domowe_event` z polami `type`, `child`, `name`, `points`, `balance`, `together` i `lead`. Gdy dzieci robią zadanie razem, każde ma swoje zdarzenie, `together` zawiera imiona ich wszystkich, a `lead` jest `true` tylko w jednym z nich. Warunek na `lead` sprawia, że powiadomienie przychodzi raz na całą grupę. Przykład powiadomienia dla rodzica (zmień nazwę telefonu na swoją):

```yaml
alias: Dziecko zgłosiło zadanie
triggers:
  - trigger: event
    event_type: obowiazki_domowe_event
    event_data:
      type: chore_claimed
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.lead }}"
actions:
  - action: notify.mobile_app_telefon_rodzica
    data:
      title: "{{ trigger.event.data.together | join(', ') or trigger.event.data.child }}"
      message: "Do sprawdzenia: {{ trigger.event.data.name }}"
```

Typy zdarzeń: `chore_claimed`, `chore_approved`, `chore_rejected`, `chore_missed`, `chore_unapproved`, `points_returned`, `reward_requested`, `reward_approved`, `reward_rejected`, `points_adjusted`, `money_paid`, `screen_time_used`.

## Dane

Dane są w pliku `.storage/obowiazki_domowe` i trafiają do kopii zapasowych Home Assistant. **Usunięcie integracji usuwa też dzieci, punkty i historię.**

## Testy

Na Linuksie lub w WSL, z Pythonem 3.14:

```sh
pip install pytest-homeassistant-custom-component==0.13.375 home-assistant-frontend==20260930.5
python -m pytest
```
