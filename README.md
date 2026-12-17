# Kubernetes házi feladat: kétrétegű webalkalmazás (Nginx + Python), HPA és Helm
 
**Neptun-kód / namespace:** `hpccfi`  
**Docker Hub:** `dori04/python-homework`  
**Klaszter:** Docker Desktop Kubernetes (saját gép, Windows 11)
 
## Tartalom
 
1. [Az alkalmazás áttekintése](#1-az-alkalmazás-áttekintése)
2. [Architektúra](#2-architektúra)
3. [A Docker image elkészítése](#3-a-docker-image-elkészítése)
4. [Kubernetes telepítés](#4-kubernetes-telepítés)
5. [Terhelésgenerálás](#5-terhelésgenerálás)
6. [Erőforrás-kezelés](#6-erőforrás-kezelés)
7. [HPA (automatikus skálázás)](#7-hpa-automatikus-skálázás)
8. [Hibatűrés](#8-hibatűrés)
9. [Helm](#9-helm)
10. [Tesztek eredménye](#10-tesztek-eredménye)
 
---
 
## 1. Az alkalmazás áttekintése
 
Ez egy egyszerű, kétrétegű webalkalmazás, amit Kubernetesen futtatunk. A böngésző az **Nginx**-hez fordul, az Nginx pedig továbbítja a kéréseket a **Python backendnek**. Egy harmadik, külön program (a **terheléskeltő**) folyamatosan számolási kéréseket küld a backendnek. Ettől megnő a backend CPU-használata, és a Kubernetes **automatikusan több backend példányt indít** (HPA). Az egész alkalmazás egy **Helm chartba** van csomagolva, egy paranccsal telepíthető, frissíthető és törölhető.
 
### Az alkalmazás részei
 
| Rész | Mit csinál | Kubernetes objektumok |
|---|---|---|
| **Nginx frontend** | Kiszolgálja a HTML oldalt, és továbbítja az `/api/...` kéréseket a Pythonnak | Deployment (1 pod), NodePort Service, ConfigMap |
| **Python backend** | Flask alkalmazás: JSON válaszokat ad, és CPU-igényes számolást végez | Deployment (2–5 pod), ClusterIP Service, HPA |
| **Load generator** | Ugyanaz a Python image, de más módban fut (`APP_MODE=load-generator`). Rendszeresen hívja a `/api/compute`-ot | Deployment (1 pod), ConfigMap |
 
### A backend végpontjai
 
| Végpont | Mit ad vissza |
|---|---|
| `/api/message` | Egy egyszerű JSON üzenet |
| `/api/info` | A kiszolgáló pod neve (hostname) és a verzió. Ebből látszik, hogy a kérések szétoszlanak a podok között |
| `/api/compute?seconds=N` | Prímszámokat számol N másodpercig (legfeljebb 15), majd visszaadja az eredményt, a futási időt és a hostname-et |
| `/health` | `200 OK`, ha az alkalmazás működik. A Kubernetes ezzel ellenőrzi a podokat (readiness és liveness probe) |
 
### Fontos döntések
 
| Téma | Választás |
|---|---|
| Namespace | `hpccfi` (a 10.3 pont szerint minden erőforrás a Neptun-kódos namespace-ben van). A feladat néhány helyen `webapp` namespace-t említ, ez ellentmond a 10.3-nak, ezért a `webapp` a **Helm release neve lett**. |
| Backend Service port | `8123` (ClusterIP) |
| Nginx NodePort | `31250` |
| Image | `dori04/python-homework:1.0` (frissítéshez `2.0`). |
| Klaszter | Docker Desktop Kubernetes a saját gépen, metrics-serverrel |
 
### A repository felépítése
 
```
kubernetes-homework/
├── python-app/        Flask alkalmazás és Dockerfile
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/             Nginx beállítás és HTML oldal
│   ├── index.html
│   └── nginx.conf
├── k8s/               Nyers Kubernetes manifestek (Helm előtti változat)
├── loadtest/          Három terhelési szint (low, medium, high) ConfigMapként
├── helm/webapp/       A Helm chart (hpccfiHW)
│   ├── Chart.yaml
│   ├── values.yaml
│   ├── templates/
│   └── README.md
├── screenshots/       Képernyőképek
├── deploy.sh          Telepítő script (Helm)
└── README.md
```
 
---
 
## 2. Architektúra
 
```
Böngésző / curl
     |  NodePort 31250
     v
+----------------+   http://python-backend:8123   +-------------------------+
| nginx-frontend | -----------------------------> | python-backend (2-5 pod)|
| 1 pod          |                                | ClusterIP Service :8123 |
| ConfigMap      |                                | -> pod :5000            |
+----------------+                                | HPA: CPU cél 50%        |
                                                  +-------------------------+
                                                             ^
+------------------------+  http://python-backend:8123       |
| python-load-generator  | ----------------------------------+
| 1 pod, ConfigMap       |  (ugyanaz az image, APP_MODE=load-generator)
+------------------------+
```
 
**Hogyan kommunikálnak az elemek?**
 
1. A böngésző a `localhost:31250` címen éri el az Nginx-et (NodePort Service).
2. Az Nginx a Service **DNS nevét** használja: `http://python-backend:8123`. Podok IP-címét sehol nem írtuk be, mert az IP-k változnak, a Service neve viszont állandó.
3. A Service szétosztja a kéréseket a Ready állapotú backend podok között.
4. A terheléskeltő **nem az Nginx-en át**, hanem közvetlenül a `python-backend` Service-t hívja.
5. A HPA a metrics-serverből kapja a backend podok CPU-használatát, és ez alapján növeli vagy csökkenti a podok számát (2 és 5 között).
6. Az Nginx beállítása és a terheléskeltő paraméterei ConfigMapban vannak, ezért változtatásukhoz nem kell új image-et építeni.
 
---
 
## 3. A Docker image elkészítése
 
Egyetlen image van, a backend és a terheléskeltő is ezt használja. Hogy melyik módban fut, azt az `APP_MODE` környezeti változó dönti el:
 
| `APP_MODE` | Mit csinál |
|---|---|
| `server` | Elindítja a Flask szervert az 5000-es porton |
| `load-generator` | Nem indít szervert, hanem ismétlődően hívja a backend `/api/compute` végpontját |
 
A `Dockerfile` röviden: hivatalos `python:3.12-slim` alap, függőségek telepítése (`flask`, `requests`), az `app.py` bemásolása, `EXPOSE 5000`.
 
**Építés és kipróbálás (PowerShell):**
 
```powershell
cd C:\Users\Lenovo\kontener\kubernetes-homework
docker login -u dori04
docker build -t dori04/python-homework:1.0 .\python-app
docker run --rm -p 5000:5000 dori04/python-homework:1.0
```
 
Egy másik ablakban:
 
```powershell
curl.exe http://localhost:5000/api/message
curl.exe http://localhost:5000/api/info
curl.exe "http://localhost:5000/api/compute?seconds=2"
curl.exe http://localhost:5000/health
```
 
**Feltöltés a Docker Hubra:**
 
```powershell
docker push dori04/python-homework:1.0
```
 
---
 
## 4. Kubernetes telepítés
 
### 4.1 Előkészületek
 
- Docker Desktopban be van kapcsolva a Kubernetes, és a `docker-desktop` context az aktív: `kubectl config use-context docker-desktop`
- Telepítve van a **metrics-server** (a `kubectl top` és a HPA ehhez kell). Helyi klaszteren a `--kubelet-insecure-tls` kapcsoló is szükséges.
- A namespace létezik: `kubectl create namespace hpccfi`
 
### 4.2 A manifestek
 
| Fájl (`k8s/`) | Mit hoz létre |
|---|---|
| `python-deployment.yaml` | `python-backend` Deployment, 2 replika, readiness és liveness probe a `/health`-re, erőforrás-korlátok |
| `python-service.yaml` | `python-backend` ClusterIP Service, port 8123, targetPort 5000 |
| `python-hpa.yaml` | `python-hpa`, 2–5 replika, CPU cél 50% |
| `nginx-configmap.yaml` | Nginx beállítás és HTML oldal (a fájlokból generálva) |
| `nginx-deployment.yaml` | `nginx-frontend` Deployment, a ConfigMap be van csatolva |
| `nginx-service.yaml` | `nginx-frontend` NodePort Service, port 80, nodePort 31250 |
| `load-generator-configmap.yaml` | `load-generator-config` (a feladat kezdőértékeivel) |
| `load-generator-deployment.yaml` | `python-load-generator` Deployment, a ConfigMap `envFrom`-mal van betöltve |
 
### 4.3 Telepítés lépései
 
Az Nginx ConfigMap generálása a fájlokból (így nem lehet benne behúzási hiba):
 
```powershell
$yaml = kubectl create configmap nginx-config -n hpccfi --from-file=default.conf=nginx\nginx.conf --from-file=index.html=nginx\index.html --dry-run=client -o yaml
[System.IO.File]::WriteAllLines("$PWD\k8s\nginx-configmap.yaml", $yaml)
```
 
Telepítés:
 
```powershell
kubectl apply -f k8s\python-deployment.yaml -f k8s\python-service.yaml -f k8s\python-hpa.yaml
kubectl apply -f k8s\nginx-configmap.yaml -f k8s\nginx-deployment.yaml -f k8s\nginx-service.yaml
kubectl apply -f k8s\load-generator-configmap.yaml
kubectl apply -f loadtest\low.yaml
kubectl apply -f k8s\load-generator-deployment.yaml
kubectl get all -n hpccfi
```
 
A feladat kezdőértékei (3 kérés × 5 mp, 1 mp szünet) rögtön felskáláznák a HPA-t. Hogy a **2 replikás induló állapotot** (A kísérlet) látni lehessen, a terheléskeltőt az `loadtest\low.yaml` alacsony értékeivel indítottuk.
 
Törlés (a Helm előtt ezt kell megtenni, mert különben ütköznének az erőforrások):
 
```powershell
kubectl delete -f k8s\
```
 
### 4.4 Működés ellenőrzése
 
A frontend a **http://localhost:31250** címen érhető el:
 
![Az Nginx frontend oldala](screenshots/1.png)
 
A `/api/message` végpont válasza (az Nginx-en át a Pythontól):
 
![A /api/message válasza](screenshots/message2.png)
 
A `/api/info` többször hívva **két különböző hostname-et** ad, vagyis a Service szétosztja a kéréseket a két backend pod között:
 
![A /api/info két különböző hostname-mel](screenshots/info.png)
 
### 4.5 Frissítések (konfiguráció és alkalmazás)
 
**Nginx HTML módosítása.** A `nginx\index.html` átírása után a ConfigMap újragenerálása (lásd fent), majd:
 
```powershell
kubectl apply -f k8s\nginx-configmap.yaml
kubectl rollout restart deployment/nginx-frontend -n hpccfi
```
 
Az újraindítás azért kell, mert a fájl-alapú ConfigMap módosítást a futó pod nem veszi észre magától.
 
**Python alkalmazás frissítése (rolling update).** Az `app.py`-ban átírtuk az üzenetet (`Hello from Python! v2`) és a verziót (`2.0`), új image-et építettünk `2.0` címkével, és átállítottuk a Deploymentet:
 
```powershell
docker build -t dori04/python-homework:2.0 .\python-app
docker push dori04/python-homework:2.0
kubectl set image deployment/python-backend python-backend=dori04/python-homework:2.0 -n hpccfi
kubectl rollout status deployment/python-backend -n hpccfi
```
 
A Kubernetes **fokozatosan** cseréli le a podokat: előbb elindít egy újat, és csak akkor állítja le a régit, ha az új már kész. Így az alkalmazás közben is elérhető marad.
 
Frissítés előtt (1.0):
 
![Az üzenet a frissítés előtt](screenshots/message2.png)
 
Frissítés után (2.0):
 
![Az üzenet a frissítés után](screenshots/message1.png)
 
A frissítés közbeni podcseréről nem készítettem külön képernyőképet. A végeredményt a fenti két kép mutatja: ugyanaz a cím előbb a régi (`Hello from Python!`), majd az új szöveget (`Hello from Python! v2`) adta vissza. Az alapértelmezett rolling update beállítással, 2 replikánál előbb elindul egy új pod, és csak utána áll le egy régi. Ezért a frissítés alatt is mindig volt Ready állapotú backend pod.
 
**Terheléskeltő konfiguráció módosítása.** Lásd az 5. fejezetet.
 
---
 
## 5. Terhelésgenerálás
 
### 5.1 Hogyan működik?
 
A terheléskeltő (`APP_MODE=load-generator`) ezt csinálja, végtelen ciklusban:
 
1. Beolvassa a beállításokat a környezeti változókból (ezeket a ConfigMap adja).
2. Elindít egyszerre `CONCURRENT_REQUESTS` db kérést a `BACKEND_URL/api/compute` végpontra (`ThreadPoolExecutor`-ral).
3. Megvárja, amíg mind befejeződik, és kiírja az eredményt vagy a hibát a naplóba.
4. Vár `REQUEST_INTERVAL` másodpercet, és kezdi elölről.
 
### 5.2 A `load-generator-config` ConfigMap paraméterei
 
| Paraméter | Jelentése | Kezdőérték |
|---|---|---|
| `BACKEND_URL` | A backend Service címe | `http://python-backend:8123` |
| `REQUEST_INTERVAL` | Várakozás két kérés-csomag között (mp) | `1` |
| `COMPUTE_DURATION` | Egy számolás hossza (mp, max. 15) | `5` |
| `CONCURRENT_REQUESTS` | Egyszerre induló kérések száma | `3` |
 
### 5.3 A három terhelési szint
 
| Szint | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | `REQUEST_INTERVAL` | Várt hatás |
|---|---|---|---|---|
| Alacsony (`loadtest/low.yaml`) | 1 | 1 | 30 | Alig terhelt backend, 2 replika |
| Közepes (`loadtest/medium.yaml`) | 2 | 2 | 30 | Érezhetően nagyobb CPU-használat |
| Magas (`loadtest/high.yaml`) | 10 | 10 | 1 | Nagy CPU-terhelés, a HPA felskáláz |
 
A szint váltása:
 
```powershell
kubectl apply -f loadtest\medium.yaml
kubectl rollout restart deployment/python-load-generator -n hpccfi
```
 
A **restart azért kell**, mert a ConfigMapból környezeti változóként átvett értékek a már futó konténerben nem frissülnek.
 
Ellenőrzés, hogy az új érték tényleg bekerült a konténerbe (a közepes szint értékei):
 
![A terheléskeltő környezeti változói a módosítás után](screenshots/3.png)
 
### 5.4 Mit tapasztaltunk?
 
A pod-ok CPU-használata a három szinten (`kubectl top pods -n hpccfi`):
 
| Szint | Backend pod CPU-használata | Kép |
|---|---|---|
| Alacsony | kb. 1m pod-onként (2 backend pod, a magas terhelés utáni, visszaállt állapotban) | `low2.png` |
| Közepes | kb. 69m pod-onként | `medium2.png` |
| Magas | 5 pod, többségük 460–470m körül (a 500m-es korlát közelében) | `high2.png` |
 
---
 
## 6. Erőforrás-kezelés
 
### 6.1 A beállított értékek
 
| Komponens | CPU request | CPU limit | Memória request | Memória limit |
|---|---|---|---|---|
| Python backend | 100m | 500m | 128Mi | 256Mi |
| Nginx frontend | 50m | 250m | 64Mi | 128Mi |
| Terheléskeltő | 50m | 200m | 64Mi | 128Mi |
 
### 6.2 Kérdések és válaszok
 
**1. Mi a különbség a CPU request és a CPU limit között?**  
A **request** az a CPU-mennyiség, amit a pod garantáltan megkap. A Kubernetes ez alapján dönti el, melyik gépre tegye a podot, és a HPA is ehhez viszonyítja a használatot. A **limit** a felső határ, ennél többet a konténer nem használhat.
 
**2. Mi történik, ha egy konténer a limitnél több CPU-t akar használni?**  
A konténert **lassítják** (CPU throttling). Nem állítják le és nem indítják újra, csak nem kap több CPU-időt a határnál.
 
**3. Mi történik, ha egy konténer túllépi a memória-limitet?**  
A konténert **leállítják** (`OOMKilled`), és a Kubernetes újraindítja. A memória nem "lassítható", ezért itt a leállítás a következmény.
 
**4. Miért fontos a CPU request a HPA-nak?**  
A HPA a **használat és a request hányadosát** számolja százalékban. Ha nincs request, nincs mihez viszonyítani, és a HPA nem tud százalékot számolni. Nálunk a request 100m, a cél 50%, vagyis a HPA akkor skáláz, ha egy pod átlagosan 50m fölött használ.
 
**5. Melyik komponens fogyasztja a legtöbb CPU-t a magas terhelésnél?**  
A **Python backend**, mert ő végzi a prímszám-számolást. Az Nginx és a terheléskeltő csak vár és továbbít. A képen is látszik:
 
![kubectl top pods magas terhelésnél](screenshots/high2.png)
 
A backend podok 196m–471m között használnak, az Nginx 0m-et, a terheléskeltő 3m-et. A memóriahasználat mindenhol csak 4–28Mi, messze a limitek alatt.
 
Alacsony terhelésnél (a magas terhelés után, amikor a HPA már visszaállt 2 replikára) és közepes terhelésnél:
 
![kubectl top pods alacsony terhelésnél, 2 backend poddal](screenshots/low2.png)
 
![kubectl top pods közepes terhelésnél](screenshots/medium2.png)
 
---
 
## 7. HPA (automatikus skálázás)
 
### 7.1 A beállítás
 
| Paraméter | Érték |
|---|---|
| Név | `python-hpa` |
| Cél | a `python-backend` Deployment |
| Minimum / maximum replika | 2 / 5 |
| Metrika | CPU-kihasználtság, cél: 50% |
| API verzió | `autoscaling/v2` |
 
### 7.2 Hogyan függ össze a request, a kihasználtság és a skálázás?
 
- **Kihasználtság** = a pod tényleges CPU-használata ÷ a pod CPU requestje. Például 69m használat 100m request mellett 69%.
- A HPA az összes podra átlagolja ezt, és ezt hasonlítja a 50%-os célhoz.
- A kívánt podszám képlete: **új replikaszám = fölfelé kerekítve (jelenlegi replikaszám × mért % ÷ cél %)**, de mindig a 2 és 5 közé szorítva.
- A kihasználtság **100% fölé is mehet**, mert a limit (500m) nagyobb a requestnél (100m). Ezért láttunk 427%-ot.
- A HPA nem azonnal ugrik, hanem lépésenként nő, és a metrikák is késnek, ezért a képen 2 → 3 → 5 a változás.
 
### 7.3 A–C kísérletek
 
**A kísérlet: alacsony terhelés, 2 replika.** A telepítés után a HPA a minimumon, 2 replikán maradt, a CPU-kihasználtság 1% és 36% között ingadozott (a terhelés löketekben jön, ezért változik a mért érték):
 
![HPA alacsony és közepes terhelésnél](screenshots/medium1.png)
 
Az indulási állapotról (frissen telepítve, alacsony terheléssel) külön képernyőképünk nincs. A fenti HPA-kimenet viszont a terhelés emelése előtti időszakot mutatja: végig `REPLICAS: 2`, és a kihasználtság az 50%-os cél alatt marad. A 2 replikás állapotot a C kísérlet képe is mutatja.
 
**B kísérlet: felskálázás.** A terhelést magasra állítottuk. A HPA kimenete (`kubectl get hpa -n hpccfi -w`):
 
![HPA felskálázás 5 replikára](screenshots/high1.png)
 
| Kor | CPU (mért/cél) | Replika |
|---|---|---|
| 11 perc | 36% / 50% | 2 |
| 12 perc | 69% / 50% | 2 |
| 13 perc | 274% / 50% | 3 |
| 14 perc | 427% / 50% | **5** |
 
A replikák száma **5-nél megállt**, a maximum fölé nem ment. A terhelt podok CPU-használata közben a limit közelében volt (lásd a `high2.png` képet a 6.2 pontban).
 
**C kísérlet: leskálázás.** A magas terhelés után visszaállítottuk az alacsony szintet (`kubectl apply -f loadtest\low.yaml` és restart). A HPA nem azonnal, hanem a stabilizációs idő (~ 5 perc) elteltével kezdte csökkenteni a replikák számát, és a Deployment végül visszaállt **2 replikára**. A leskálázás azért lassú, mert a Kubernetes így védi az alkalmazást a hirtelen ingadozástól.

A végeredményt ez a kép mutatja: már csak 2 backend pod fut, kb. 1m CPU-használattal:
 
![A leskálázás után 2 backend pod fut](screenshots/low2.png)
 
A két megmaradt pod (`python-backend-54ff745599-n85fh` és `...-rgzfm`) ugyanaz, ami a magas terhelés alatt is futott, és a `/api/info` kimenetében is szerepelt (lásd a 4.4 pontot). Vagyis a HPA az újonnan indított podokat szüntette meg.
 
---
 
## 8. Hibatűrés
 
### 8.1 Python backend pod törlése
 
Kitöröltünk egy backend podot (`python-backend-54ff745599-rgzfm`), és figyeltük a podokat:
 
```powershell
kubectl get pods -n hpccfi
kubectl delete pod <POD-NEVE> -n hpccfi
kubectl get pods -n hpccfi -w
```
 
![Pod törlése és újraindulása](screenshots/2.png)
 
**Eredmény:** a régi pod `Terminating` lett, és **azonnal megjelent egy új** (`python-backend-54ff745599-wxl6z`): `Pending`, majd `ContainerCreating`, majd `Running`, kb. 3 másodperc alatt. Közben a másik backend pod végig futott, így a Service tovább kiszolgálta a kéréseket, az Nginx-en át is.
 
### 8.2 Nginx pod törlése
 
Ugyanazon a képen látszik az Nginx pod is: a régi (`nginx-frontend-66f9bcc896-zgzsr`) leállt, és a Kubernetes létrehozott helyette egy újat (`nginx-frontend-66f9bcc896-h5qvg`), ami 1 másodperc alatt `Running` lett. Utána a frontend újra elérhető.
 
### 8.3 Magyarázat
 
**Mi a Deployment szerepe?**  
Leírja a kívánt állapotot (melyik image, hány replika, mennyi erőforrás), és kezeli a ReplicaSeteket. Ő végzi a frissítéseket (rolling update) és a visszavonásokat is.
 
**Mi a ReplicaSet szerepe?**  
Azt figyeli, hogy mindig annyi pod fusson, amennyit a Deployment kér. Ha egy pod eltűnik vagy meghibásodik, a ReplicaSet újat hoz létre.
 
**Mi a Service szerepe?**  
Egy **állandó cím és DNS név**, ami mögött a podok cserélődhetnek. Címkék (label) alapján kiválasztja a podokat, és elosztja közöttük a forgalmat. Csak a Ready állapotú podoknak küld kérést.
 
**Miért nem romlik el véglegesen az alkalmazás egy pod törlésétől?**  
A ReplicaSet észreveszi, hogy kevesebb pod fut a kívántnál, és újat indít. Közben a Service a megmaradt podokhoz irányítja a forgalmat, így az alkalmazás elérhető marad.
 
**Mi történik a HPA replikaszámával, ha törlünk egy Python podot?**  
A HPA csak a Deployment *kívánt* replikaszámát állítja a CPU alapján. A törölt podot a ReplicaSet pótolja, így a szám rövid időre csökken, aztán visszaáll. (A HPA a nem-Ready podokat nem számolja bele az átlagba.)
 
---
 
## 9. Helm
 
A teljes alkalmazás a `helm/webapp` chartban van (a chart neve: `hpccfiHW`). A chart minden erőforrást tartalmaz: a backend Deploymentet és Service-t, a HPA-t, az Nginx Deploymentet, Service-t és ConfigMapet, a terheléskeltő Deploymentet és ConfigMapet. A beállítások a `values.yaml`-ban vannak, a sablonokhoz nem kell nyúlni. A részletes leírás a [helm/webapp/README.md](helm/webapp/README.md) fájlban van.
 
A namespace-t a Helm hozza létre (`--create-namespace`), nem a chart része.
 
### 9.1 Telepítés és frissítés
 
Egyetlen paranccsal, ami telepít, ha még nincs release, és frissít, ha már van (Git Bash-ből):
 
```bash
./deploy.sh
```
 
A script ezt futtatja: `helm upgrade --install webapp ./helm/webapp --namespace hpccfi --create-namespace`, majd kiírja a release állapotát.
 
Előtte érdemes ellenőrizni a chartot:
 
```powershell
helm lint .\helm\webapp
helm template webapp .\helm\webapp --namespace hpccfi
```
 
A telepítés után:
 
```powershell
helm list -n hpccfi
helm status webapp -n hpccfi
helm get values webapp -n hpccfi
```
 
A sikeres telepítés (`REVISION: 1`, `STATUS: deployed`, "Install complete"):
 
![A Helm telepítés](screenshots/helm_install.png)
 
### 9.2 Konfiguráció módosítása és upgrade
 
Átírtunk egy értéket a `values.yaml`-ban (a terheléskeltő `requestInterval` értékét), és újra lefuttattuk a `./deploy.sh`-t. A Helm frissítette a release-t (`REVISION: 3`, "Upgrade complete"):
 
![A Helm upgrade](screenshots/helm_upgrade.png)
 
A terheléskeltő podja magától újraindul, mert a sablonban egy `checksum/config` annotáció követi a ConfigMap tartalmát. Így az új érték a futó alkalmazásba is eljut, külön restart nélkül.
 
### 9.3 Eltávolítás
 
```powershell
helm uninstall webapp -n hpccfi
```
 
**Mit töröl?** A release összes erőforrását: a Deploymenteket, ReplicaSeteket, podokat, Service-eket, a HPA-t és a ConfigMapeket.  
**Mi marad?** A **namespace** (`hpccfi`), mert nem a chart hozta létre ilyen erőforrásként, hanem a `--create-namespace` kapcsoló vagy kézi létrehozás. Az alkalmazás a `./deploy.sh`-val újra telepíthető.
 
A Helm működése szerint a parancs után a `kubectl get all -n hpccfi` üres listát ad, a `kubectl get ns hpccfi` viszont még mutatja a namespace-t, és a `./deploy.sh` újra telepíti az egész alkalmazást.
 
---
 
## 10. Tesztek eredménye
 
| # | Teszt | Elvárt eredmény | Bizonyíték |
|---|---|---|---|
| 1 | Frontend elérése | Az Nginx visszaadja a HTML oldalt | [1.png](screenshots/1.png) |
| 2 | `/api/message` hívása | A Python JSON-t ad | [message2.png](screenshots/message2.png) |
| 3 | `/api/info` többször | Különböző hostname-ek látszanak | [info.png](screenshots/info.png) |
| 4 | `/api/compute` hívása | CPU-igényes számolás fut | Szöveges: a terheléskeltő ezt a végpontot hívja, és ettől nőtt a backend podok CPU-ja ([high2.png](screenshots/high2.png)). A frontend "Run computation" gombja ugyanezt hívja. |
| 5 | Backend replikák | Legalább 2 Python pod fut | [medium1.png](screenshots/medium1.png) (HPA: 2 replika), [2.png](screenshots/2.png) |
| 6 | Erőforrás-fogyasztás | CPU és memória metrikák elérhetők | [low2.png](screenshots/low2.png), [medium2.png](screenshots/medium2.png), [high2.png](screenshots/high2.png) |
| 7 | Terhelés növelése | A Python CPU-ja nő | [high2.png](screenshots/high2.png) |
| 8 | HPA megfigyelése | A replikák száma nő, max. 5 | [high1.png](screenshots/high1.png) |
| 9 | Terhelés csökkentése | A replikák száma visszamegy 2-re | [low2.png](screenshots/low2.png): a leskálázás után 2 backend pod (leírás a 7.3 pontban) |
| 10 | Python pod törlése | A Kubernetes új podot hoz létre | [2.png](screenshots/2.png) |
| 11 | Nginx pod törlése | A Kubernetes új podot hoz létre | [2.png](screenshots/2.png) |
| 12 | ConfigMap módosítása | Az új beállítás érvényesül | [3.png](screenshots/3.png) |
| 13 | Python image frissítése | Rolling update | [message2.png](screenshots/message2.png) (1.0), [message1.png](screenshots/message1.png) (2.0) |
| 14 | Telepítés Helmmel | Minden erőforrás települ | [helm_install.png](screenshots/helm_install.png) |
| 15 | Frissítés Helmmel | A konfiguráció változása életbe lép | [helm_upgrade.png](screenshots/helm_upgrade.png) |
| 16 | Eltávolítás Helmmel | A release megszűnik | Szöveges leírás a 9.3 pontban |

 
