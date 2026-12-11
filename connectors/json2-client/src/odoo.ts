// Client minimal de l'API JSON-2 d'Odoo 19/20 (POST /json/2/<modèle>/<méthode>, clé API en bearer).
// Zéro dépendance runtime : exécutable directement avec Node 24+.
// Chaque appel est sa propre transaction côté Odoo.

import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';

export class ErreurOdoo extends Error {
  readonly statut: number;
  readonly nom?: string;

  constructor(statut: number, message: string, nom?: string) {
    super(`Odoo ${statut}${nom ? ` ${nom}` : ''} : ${message}`);
    this.statut = statut;
    this.nom = nom;
  }
}

export class OdooClient {
  private readonly url: string;
  private cle: string;
  private readonly base?: string;

  constructor(url: string, cle: string, base?: string) {
    this.url = url.replace(/\/+$/, '');
    this.cle = cle;
    this.base = base;
  }

  utiliserCle(cle: string): void {
    this.cle = cle;
  }

  async appeler<T>(
    modele: string,
    methode: string,
    corps: Record<string, unknown> = {},
  ): Promise<T> {
    const entetes: Record<string, string> = {
      Authorization: `bearer ${this.cle}`,
      'Content-Type': 'application/json; charset=utf-8',
      'User-Agent': 'odoo-json2-client/1.0',
    };
    if (this.base) {
      entetes['X-Odoo-Database'] = this.base;
    }

    const rep = await fetch(`${this.url}/json/2/${modele}/${methode}`, {
      method: 'POST',
      headers: entetes,
      body: JSON.stringify(corps),
      signal: AbortSignal.timeout(60_000),
    });

    const brut = await rep.text();
    if (!rep.ok) {
      let message = brut.slice(0, 300) || rep.statusText;
      let nom: string | undefined;
      try {
        const err = JSON.parse(brut) as { message?: string; name?: string };
        message = err.message ?? message;
        nom = err.name;
      } catch {
        // Réponse non JSON (reverse proxy, page d'erreur HTML)
      }
      throw new ErreurOdoo(rep.status, message, nom);
    }

    return JSON.parse(brut) as T;
  }

  searchRead<T>(
    modele: string,
    domain: unknown[],
    fields: string[],
    extra: Record<string, unknown> = {},
  ): Promise<T[]> {
    return this.appeler<T[]>(modele, 'search_read', { domain, fields, ...extra });
  }

  async creer(modele: string, valeurs: Record<string, unknown>): Promise<number> {
    // mail_create_nosubscribe évite d'abonner l'utilisateur technique aux notifications
    // des fiches qu'il crée automatiquement.
    const ids = await this.appeler<number[] | number>(modele, 'create', {
      vals_list: [valeurs],
      context: { mail_create_nosubscribe: true },
    });
    const id = Array.isArray(ids) ? ids[0] : ids;
    if (typeof id !== 'number') {
      throw new ErreurOdoo(200, `create sans identifiant (${JSON.stringify(ids)})`);
    }
    return id;
  }
}

// ------------------------------------------------------------
// Rotation automatique des clés API Odoo (90 jours, renouvelées tous les 30 jours).
// Nécessite le paramètre système base.enable_programmatic_api_keys = True côté Odoo.
// ------------------------------------------------------------

const ROTATION_JOURS = 30;
const DUREE_JOURS = 90;
const JOUR_MS = 86_400_000;

export interface EtatCle {
  cle: string;
  depuis: string;
  expire_le: string | null;
}

export class CleApi {
  private readonly fichier: string;
  private readonly cleEnv: string | undefined;
  private readonly etiquette: string;
  private readonly log: (m: string) => void;

  constructor(
    fichier: string,
    cleEnv: string | undefined,
    log: (m: string) => void,
    etiquette = 'Connecteur API',
  ) {
    this.fichier = fichier;
    this.cleEnv = cleEnv;
    this.etiquette = etiquette;
    this.log = log;
  }

  private async lire(): Promise<EtatCle | null> {
    try {
      return JSON.parse(await readFile(this.fichier, 'utf8')) as EtatCle;
    } catch {
      return null;
    }
  }

  private async ecrire(etat: EtatCle): Promise<void> {
    await mkdir(dirname(this.fichier), { recursive: true });
    const tmp = `${this.fichier}.tmp`;
    await writeFile(tmp, JSON.stringify(etat, null, 2), { mode: 0o600 });
    await rename(tmp, this.fichier);
  }

  async actuelle(): Promise<EtatCle> {
    const etat = await this.lire();
    if (etat) return etat;
    if (!this.cleEnv) {
      throw new Error('ODOO_API_KEY manquant (aucune clé enregistrée localement)');
    }
    const neuf: EtatCle = {
      cle: this.cleEnv,
      depuis: new Date().toISOString(),
      expire_le: null,
    };
    await this.ecrire(neuf);
    return neuf;
  }

  async renouvelerSiBesoin(odoo: OdooClient, maintenant = new Date()): Promise<boolean> {
    const etat = await this.actuelle();
    const age = (maintenant.getTime() - new Date(etat.depuis).getTime()) / JOUR_MS;
    if (age < ROTATION_JOURS) return false;

    const expire = new Date(maintenant.getTime() + DUREE_JOURS * JOUR_MS)
      .toISOString()
      .slice(0, 10);

    let nouvelle: string;
    try {
      nouvelle = await odoo.appeler<string>('res.users.apikeys', 'generate', {
        key: etat.cle,
        scope: 'rpc',
        name: `${this.etiquette} ${maintenant.toISOString().slice(0, 10)}`,
        expiration_date: expire,
      });
    } catch (e) {
      this.log(`Renouvellement de la clé Odoo impossible : ${String(e)}`);
      return false;
    }

    if (typeof nouvelle !== 'string' || nouvelle.length < 20) {
      this.log('Renouvellement de la clé Odoo : réponse inattendue');
      return false;
    }

    // Persister la nouvelle clé avant de révoquer l'ancienne.
    await this.ecrire({ cle: nouvelle, depuis: maintenant.toISOString(), expire_le: expire });
    odoo.utiliserCle(nouvelle);

    try {
      await odoo.appeler('res.users.apikeys', 'revoke', { key: etat.cle });
    } catch (e) {
      this.log(`Ancienne clé non révoquée (elle expirera seule) : ${String(e)}`);
    }

    this.log(`Clé Odoo renouvelée jusqu'au ${expire}`);
    return true;
  }
}
