# Zmiany

## 0.5.3

- Sensor „zadania do zrobienia” podaje w atrybucie `chores` także emotkę zadania (`emoji`), więc można ją pokazać na własnym ekranie albo w karcie HA. Zadanie bez emotki ma tam pusty tekst.

## 0.5.2

- Odejmowanie punktów z telefonu: w oknie „± Punkty” wybiera się „Dodaj punkty” albo „Odejmij punkty” i wpisuje samą liczbę. Wcześniej trzeba było wpisać minus, którego klawiatura liczbowa w telefonie często nie ma.

## 0.5.1

- Odejmowanie punktów o północy włącza się w zadaniu polem „Odejmuj punkty o północy, jeśli zadanie nie zostanie zrobione”. Bez zaznaczenia o północy nic nie jest odejmowane. Wcześniej za niezrobione zadanie punkty znikały zawsze, gdy kara była większa od zera, a zaznaczenie dotyczyło tylko zgłoszeń niezatwierdzonych.
- Po aktualizacji odejmowanie zostaje włączone tylko w zadaniach, które miały zaznaczone odejmowanie za niezatwierdzone. W pozostałych zaznacz je, jeśli ma działać.

## 0.5.0

- Pora dnia w zadaniu: rano, wieczorem albo obie. Zadanie na rano i wieczór, np. mycie zębów, pojawia się dwa razy dziennie, a każda pora jest osobno zgłaszana, punktowana i rozliczana. Zadanie poranne dziecko zgłasza do 12:00, a wieczorne od 17:00; godziny zmienia się w Ustawieniach. Rodzic może zgłosić zadanie o każdej porze. W panelu zadania są podzielone na rano, w ciągu dnia i wieczorem. Dotychczasowe zadania zostają bez pory dnia.
- Dziennik pokazuje zadanie zrobione wspólnie jako jeden wiersz z imionami wszystkich dzieci, zamiast osobnego, takiego samego wiersza dla każdego dziecka.
- Zdarzenie `obowiazki_domowe_event` ma nowe pola `together` (imiona dzieci, które robiły zadanie razem) i `lead` (`true` tylko w jednym zdarzeniu z grupy). Przykładowe powiadomienie z README przychodzi teraz raz na wspólne zadanie, a nie raz na każde dziecko.
- W „Do zatwierdzenia” kliknięcie „Zatwierdź” blokuje też „Odrzuć” (i odwrotnie), dopóki HA nie odpowie.

## 0.4.0

- Zakładka „Dziennik” zamiast „Historii”: co, kto i kiedy zrobił, z podziałem na dni. Widać godzinę zgłoszenia, godzinę zatwierdzenia i konto, które zatwierdziło.
- Filtry w dzienniku: wybrane dziecko oraz zrobione, niezrobione albo wszystkie zmiany.
- Dziennik przechowuje 3000 ostatnich wpisów zamiast 500.

## 0.3.1

- Naprawa błędu „not a valid option, did you mean 'child_ids'” na urządzeniach, które miały otwarty panel w trakcie aktualizacji.
- Otwarty panel sam wczytuje się ponownie po aktualizacji integracji.

## 0.3.0

- Paleta emoji przy dzieciach, zadaniach i nagrodach.
- Przycisk „Zrobione wspólnie” przy zadaniach wspólnych.
- Opcja w zadaniu: o północy odejmij punkty także za niezatwierdzone. Po późniejszym zatwierdzeniu punkty wracają.
- „Jednak zrobione”: rodzic może uznać niezrobione zadanie do 7 dni wstecz.

## 0.2.0

- Zadanie kilkorga dzieci pokazuje się raz, z wyborem, kto je zrobił. Za robienie razem każde dziecko dostaje 75% punktów.
- Zakładka „Punkty i salda”.

## 0.1.0

- Pierwsza wersja: dzieci, zadania, punkty, nagrody i panel w Home Assistant.
