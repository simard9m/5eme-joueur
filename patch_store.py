"""Ajoute uniquement les statuts d'analyse au catalogue admin existant."""
from pathlib import Path
import ast
import shutil

path = Path(__file__).resolve().parent / 'app' / 'store.py'
old = "decks = [dict(r) for r in db.execute('SELECT * FROM decks ORDER BY name COLLATE NOCASE,id')]"
new = '''decks = [dict(r) for r in db.execute("""
                    SELECT d.*,
                        CASE
                            WHEN a.deck_id IS NULL THEN 'never'
                            WHEN a.source_decklist = d.decklist
                                AND a.source_commander = d.commander THEN 'valid'
                            ELSE 'stale'
                        END AS analysis_status,
                        json_extract(a.result_json, '$.total_found') AS analysis_found,
                        json_extract(a.result_json, '$.total_expected') AS analysis_expected,
                        COALESCE(json_array_length(a.result_json, '$.warnings'), 0) AS analysis_warnings
                    FROM decks d
                    LEFT JOIN deck_analysis a ON a.deck_id = d.id
                    ORDER BY d.name COLLATE NOCASE, d.id
                """)]'''

def main():
    if not path.is_file():
        raise SystemExit('app/store.py introuvable. Place ce script à la racine de ton projet existant.')
    source = path.read_text(encoding='utf-8-sig')
    if 'END AS analysis_status' in source:
        print('Le catalogue admin possède déjà les statuts. Aucun changement.')
        return
    if 'CREATE TABLE IF NOT EXISTS deck_analysis' not in source or source.count(old) != 1:
        raise SystemExit('Version de store.py différente de celle attendue. Aucun fichier modifié.')
    updated = source.replace(old, new, 1)
    ast.parse(updated)
    backup = path.with_name('store.py.before-ui-patch')
    if backup.exists():
        raise SystemExit(f'Sauvegarde déjà présente : {backup}. Aucun fichier modifié.')
    shutil.copy2(path, backup)
    path.write_text(updated, encoding='utf-8')
    print('Catalogue admin mis à jour. Sauvegarde :', backup)

if __name__ == '__main__':
    main()
