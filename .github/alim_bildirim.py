"""Yeni kamu alım ilanları için öğrenim düzeyine göre bildirim gönderir (Firebase Cloud Messaging).

Konular: alim_l (lise), alim_o (önlisans), alim_u (lisans), alim_hepsi (tüm kamu alımları).
- İlk çalışmada mevcut ilanları "görüldü" sayar, bildirim göndermez (eski ilanlar yağmasın).
- 22:00–08:00 arası göndermez; ilanlar bir sonraki çalışmaya kalır.
- Bir konuya günde en fazla 3 bildirim; çok ilan varsa tek bildirimde toplanır.
Anahtar: FCM_SERVICE_ACCOUNT (GitHub gizli değişkeni). Yoksa ne gönderileceğini yazar, kayıt tutmaz.
"""
import datetime, json, os, re, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bildirim import send, short  # noqa: E402

KAYIT = ".github/alim_bildirim_kayit.json"
AD = {"l": "lise", "o": "önlisans", "u": "lisans"}
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLUK = 3


def tr_lower(s):
    return str(s).replace("I", "ı").replace("İ", "i").lower()


def kisa_ad(x):
    """'Doğa Koruma Milli Parklar Genel Müdürlüğü Sözleşmeli Personel Alım İlanı' -> 'Doğa Koruma Milli Parklar Genel Müdürlüğü'"""
    t = x.get("t", "")
    for kes in [" Sözleşmeli", " Personel Alım", " Memur Alım", " Zabıta", " Alım İlanı", "’ndan", "'ndan", "ndan ", "nden "]:
        i = t.find(kes)
        if i > 12:
            t = t[:i]
            break
    t = re.sub(r"(Başkanlığı|Müdürlüğü|Rektörlüğü|Bakanlığı|Kurumu|Kurulu)(n|’n|'n)?(dan|den)$", r"\1", t.strip())
    return short(t, 60)


def tarih(iso):
    d = datetime.date.fromisoformat(iso)
    return "%d %s" % (d.day, AYLAR[d.month - 1])


def main():
    now = datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
    today = now.date()
    items = json.load(open("ilanlar.json", encoding="utf-8")).get("items", [])
    try:
        k = json.load(open(KAYIT, encoding="utf-8"))
    except Exception:
        k = None
    kamu = [x for x in items if x.get("c") == "kamu"]
    if k is None:
        k = {"goruldu": sorted(x["id"] for x in kamu), "gun": today.isoformat(), "sayac": {}}
        json.dump(k, open(KAYIT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print("İlk çalışma: %d ilan görüldü sayıldı, bildirim yok." % len(kamu))
        return
    if k.get("gun") != today.isoformat():
        k["gun"], k["sayac"] = today.isoformat(), {}
    goruldu = set(k.get("goruldu", []))
    yeni = []
    for x in kamu:
        if x["id"] in goruldu or "e" not in x:
            continue  # öğrenim etiketi henüz yoksa bir sonraki çalışmayı bekle
        tl = tr_lower(x.get("t", ""))
        if x.get("x") or "iptal" in tl or "düzeltme" in tl:
            goruldu.add(x["id"])
            continue
        if x.get("sb") and x["sb"] < (today + datetime.timedelta(days=1)).isoformat():
            goruldu.add(x["id"])  # son günü bugün/geçmiş: bildirmeye değmez
            continue
        yeni.append(x)
    print("Yeni kamu alımı:", len(yeni))
    if not yeni:
        k["goruldu"] = sorted(goruldu)[-1500:]
        json.dump(k, open(KAYIT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        return
    if now.hour >= 22 or now.hour < 8:
        print("Sessiz saat; bildirim sonraki çalışmaya kaldı.")
        return
    yeni.sort(key=lambda x: (x.get("sb") or "9999", x["id"]))
    msgs = []

    def mesaj(topic, L, etiket):
        if k["sayac"].get(topic, 0) >= GUNLUK or not L:
            return
        if len(L) == 1:
            x = L[0]
            t = "🏛️ Yeni alım%s: %s" % (etiket, kisa_ad(x))
            b = " · ".join(s for s in [("Son başvuru " + tarih(x["sb"])) if x.get("sb") else "", (x.get("il") or "").title()] if s)
        else:
            t = "🏛️ %d yeni kamu alımı%s" % (len(L), etiket)
            b = " • ".join(kisa_ad(x) for x in L[:3]) + (" ve diğerleri" if len(L) > 3 else "")
        msgs.append(({"topic": topic}, short(t, 75), short(b or "Ayrıntılar uygulamada", 160)))
        k["sayac"][topic] = k["sayac"].get(topic, 0) + 1

    for c in "lou":
        mesaj("alim_" + c, [x for x in yeni if c in (x.get("e") or "")], " (%s)" % AD[c])
    mesaj("alim_hepsi", yeni, "")
    for tg, t, b in msgs:
        print("->", tg, "|", t, "|", b)
    if not os.environ.get("FCM_SERVICE_ACCOUNT", "").strip():
        print("FCM_SERVICE_ACCOUNT yok: deneme modu, kayıt güncellenmedi.")
        return
    bad = send(msgs, data={"sayfa": "alim"}, kanal="alim")
    if bad == len(msgs) and msgs:
        print("Hiçbiri gönderilemedi; kayıt güncellenmedi.")
        sys.exit(1)
    goruldu.update(x["id"] for x in yeni)
    k["goruldu"] = sorted(goruldu)[-1500:]
    json.dump(k, open(KAYIT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
