# Helm chart: `hpccfiHW`

Ez a chart a teljes házi feladat alkalmazását telepíti Kubernetesre: az Nginx frontendet, a Python backendet, a terheléskeltőt és a HPA-t.

## Mi az a Helm?

A Helm a Kubernetes "csomagkezelője". A chart egy csomag, amiben **sablonok** (templates) és **értékek** (values) vannak. A sablonok olyan YAML fájlok, amikben változók állnak (pl. `{{ .Values.python.replicas }}`). Az értékeket a `values.yaml` adja meg. Egy parancs telepíti az egészet, és egy másik törli.

- **Chart:** maga a csomag (ez a mappa)
- **Release:** a chart egy telepített példánya. A mi release-ünk neve: `webapp`
- **Revision:** minden telepítés vagy frissítés új számot kap (1, 2, 3, ...)

## Mit tartalmaz a chart?

| Sablon (`templates/`) | Mit hoz létre |
|---|---|
| `python-deployment.yaml` | `python-backend` Deployment (2 replika, probe-ok, erőforrás-korlátok) |
| `python-service.yaml` | `python-backend` ClusterIP Service (8123 → 5000) |
| `python-hpa.yaml` | `python-hpa` (2–5 replika, CPU cél 50%) |
| `nginx-configmap.yaml` | `nginx-config` ConfigMap (Nginx beállítás és HTML oldal) |
| `nginx-deployment.yaml` | `nginx-frontend` Deployment |
| `nginx-service.yaml` | `nginx-frontend` NodePort Service (31250) |
| `load-generator-configmap.yaml` | `load-generator-config` ConfigMap |
| `load-generator-deployment.yaml` | `python-load-generator` Deployment |

**Nem** része a chartnak a namespace. Azt a `--create-namespace` kapcsoló hozza létre telepítéskor.

## Beállítások (`values.yaml`)

Minden fontos beállítás itt módosítható, a sablonokhoz nem kell nyúlni.

| Érték | Alapérték | Jelentése |
|---|---|---|
| `python.image.repository` | `dori04/python-homework` | A Python image neve (a terheléskeltő is ezt használja) |
| `python.image.tag` | `"1.0"` | Az image verziója |
| `python.replicas` | `2` | A backend kezdeti podszáma |
| `python.service.port` | `8123` | A backend Service portja (a ConfigMapban és az Nginx beállításban is ezt használja a chart) |
| `python.resources.requests.cpu` | `100m` | Backend CPU request |
| `python.resources.limits.cpu` | `500m` | Backend CPU limit |
| `python.resources.requests.memory` | `128Mi` | Backend memória request |
| `python.resources.limits.memory` | `256Mi` | Backend memória limit |
| `hpa.minReplicas` | `2` | A HPA minimuma |
| `hpa.maxReplicas` | `5` | A HPA maximuma |
| `hpa.targetCPUUtilizationPercentage` | `50` | A CPU-kihasználtsági cél (%) |
| `nginx.image` | `nginx:1.27` | Az Nginx image |
| `nginx.replicas` | `1` | Az Nginx podjainak száma |
| `nginx.service.type` | `NodePort` | Az Nginx Service típusa |
| `nginx.service.nodePort` | `31250` | A kívülről elérhető port |
| `nginx.resources.requests.cpu` / `.memory` | `50m` / `64Mi` | Nginx request |
| `nginx.resources.limits.cpu` / `.memory` | `250m` / `128Mi` | Nginx limit |
| `loadGenerator.replicas` | `1` | A terheléskeltő podjainak száma |
| `loadGenerator.resources.requests.cpu` / `.memory` | `50m` / `64Mi` | Terheléskeltő request |
| `loadGenerator.resources.limits.cpu` / `.memory` | `200m` / `128Mi` | Terheléskeltő limit |
| `loadGenerator.config.requestInterval` | `1` | Várakozás két kérés-csomag között (mp) |
| `loadGenerator.config.computeDuration` | `5` | Egy számolás hossza (mp) |
| `loadGenerator.config.concurrentRequests` | `3` | Egyszerre induló kérések száma |

A kezdeti terhelés (3 kérés × 5 mp, 1 mp szünet) elég nagy ahhoz, hogy a HPA a telepítés után hamar felskálázzon. Ez a feladat kezdőértéke. Ha a 2 replikás nyugalmi állapotot szeretnéd látni, csökkentsd a terhelést a `values.yaml`-ban (pl. `computeDuration: 1`, `concurrentRequests: 1`, `requestInterval: 30`), és futtasd újra a telepítést.

## Használat

A parancsokat a projekt gyökeréből add ki (`kubernetes-homework`). A `deploy.sh` Git Bash-ben fut, a többi PowerShellben is.

### Ellenőrzés és előnézet

```powershell
helm lint .\helm\webapp
helm template webapp .\helm\webapp --namespace hpccfi
```

A `lint` megmondja, ha hiba van a chartban. A `template` kiírja a kész YAML-t, anélkül hogy bármit telepítene.

### Telepítés

```bash
./deploy.sh
```

A script ellenőrzi, hogy van-e `helm`, majd lefuttatja:

```bash
helm upgrade --install webapp ./helm/webapp --namespace hpccfi --create-namespace
```

Ez **telepít**, ha a release még nincs meg, és **frissít**, ha már létezik. Ezért ugyanaz a parancs szolgál mindkét célra. A végén kiírja a release állapotát.

### A release vizsgálata

```powershell
helm list -n hpccfi
helm status webapp -n hpccfi
helm get values webapp -n hpccfi
helm history webapp -n hpccfi
kubectl get all -n hpccfi
```

### Frissítés (upgrade)

1. Írj át egy értéket a `values.yaml`-ban (pl. `loadGenerator.config.requestInterval: 3`), és mentsd.
2. Futtasd újra:

```bash
./deploy.sh
```

A Helm új revíziót készít. A `load-generator-configmap.yaml` és az `nginx-configmap.yaml` tartalmát egy `checksum/config` annotáció követi a Deployment sablonjában, ezért **ha a ConfigMap változik, a podok maguktól újraindulnak** és az új beállítást használják.

Ellenőrzés:

```powershell
kubectl exec deploy/python-load-generator -n hpccfi -- env | Select-String "INTERVAL|DURATION|CONCURRENT"
```

Egy érték gyors, átmeneti módosítása a fájl átírása nélkül:

```powershell
helm upgrade webapp .\helm\webapp -n hpccfi --reuse-values --set python.image.tag=2.0
```

Fontos: a `./deploy.sh` mindig a `values.yaml` tartalmát használja, ezért a `--set`-tel beállított érték a következő `./deploy.sh` futtatásnál visszaáll, ha nem írtad át a `values.yaml`-ban is.

### Visszavonás (rollback)

```powershell
helm history webapp -n hpccfi
helm rollback webapp 1 -n hpccfi
```

### Eltávolítás

```powershell
helm uninstall webapp -n hpccfi
```

**Mit töröl?** A release összes erőforrását: Deploymenteket, ReplicaSeteket, podokat, Service-eket, a HPA-t és a ConfigMapeket.  
**Mi marad?** A `hpccfi` namespace, mert nem a chart része. Az alkalmazás a `./deploy.sh`-val újra telepíthető.

## Gyakori problémák

| Hiba | Ok | Megoldás |
|---|---|---|
| `invalid ownership metadata` | A `kubectl apply`-jal telepített, régi erőforrások még élnek | `kubectl delete -f k8s\`, majd újra `./deploy.sh` |
| `deploy.sh: bad interpreter` | A fájl sorvége CRLF | Git Bash-ben: `sed -i 's/\r$//' deploy.sh` |
| `directory name ... and chart name ... must be the same` | A `helm lint` szerint a mappa neve és a chart neve eltér | Nevezd át a mappát `helm/hpccfiHW`-re, és írd át a `CHART=` sort a `deploy.sh`-ban |
| `provided port is already allocated` | A 31250-es NodePortot más használja | Válassz másik portot, és írd át a `nginx.service.nodePort` értékét |
| A HPA `<unknown>` értéket mutat | A metrics-server nem fut | `kubectl top nodes` és `kubectl get pods -n kube-system` |
