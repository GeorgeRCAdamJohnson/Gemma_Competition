"""Final leaderboard analysis. Inputs in Outputs/_leaderboard/:
public CSV from `kaggle competitions leaderboard -d` (zip member renamed, ':' -> '-'),
lb_private.csv from kagglesdk ApiGetLeaderboardRequest (override_public=False returns private after the close)."""
import csv, glob, collections, statistics as s, math, os

D = os.path.join(os.path.dirname(__file__), '_leaderboard')
pub = {r['TeamId']: r for r in csv.DictReader(open(glob.glob(os.path.join(D, '*publicleaderboard*.csv'))[0], encoding='utf-8-sig'))}
prv = list(csv.DictReader(open(os.path.join(D, 'lb_private.csv'), encoding='utf-8')))
ps = [float(r['score']) for r in prv]
n = len(prv)
print('teams', n)

def band(score):
    hi = sum(1 for x in ps if x > score) + 1
    lo = sum(1 for x in ps if x >= score)
    return hi, lo

for t in [0.34, 0.22, 0.20, 0.18, 0.17, 0.15, 0.13, 0.03]:
    hi, lo = band(t)
    print(f'private {t:.2f}: ranks {hi}-{lo} ({100*hi/n:.1f}-{100*lo/n:.1f}%)')
print('top 5% =', round(0.05 * n), ' top 10% =', round(0.10 * n))
print('private distribution', sorted(collections.Counter(ps).items(), reverse=True))
pairs = [(float(pub[r['team_id']]['Score']), float(r['score'])) for r in prv if r['team_id'] in pub]
x, y = zip(*pairs)
mx, my = s.mean(x), s.mean(y)
print('team-level public/private corr', round(sum((a-mx)*(b-my) for a, b in pairs) /
      math.sqrt(sum((a-mx)**2 for a in x) * sum((b-my)**2 for b in y)), 3))
for t in [0.22, 0.20, 0.18]:
    g = [b for a, b in pairs if a == t]
    print(f'public {t:.2f}: n {len(g)}, mean private {s.mean(g):.3f}')
mine = [r for r in prv if pub.get(r['team_id'], {}).get('TeamMemberUserNames', '') == 'comfyops']
print('ours', mine, pub[mine[0]['team_id']]['Rank'] if mine else '')
