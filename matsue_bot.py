# Bot Matsue
# pip install -U discord.py yt-dlp   puis   python matsue_bot.py
# Le bot ne crée et ne supprime aucun salon ni rôle (sauf reconstruction anti-raid).
import unicodedata
import os, io, re, json, time, random, asyncio, datetime as dt
from collections import defaultdict, deque
import discord
from discord import app_commands as ac, ui
from discord.ext import commands, tasks

P = discord.Permissions

def L(x): return x.split('|')
MENU = {
 "Jeux": L("🎮 Gamer|🔫 Valorant|⛏️ Minecraft|🏗️ Fortnite|⚽ EA FC|🧱 Roblox|🚗 GTA V|🏎️ Rocket League|🎯 CS2|🧙 League of Legends|🦸 Overwatch|🪂 Warzone|🔺 Apex|🐉 Genshin|🌾 Stardew Valley|🔪 Among Us|💀 Dead by Daylight|⚔️ Clash Royale|🌵 Brawl Stars|🏝️ Sea of Thieves|🦖 ARK|🔧 Rust|👻 Phasmophobia|🐾 Pokémon"),
 "Plateformes": L("🖥️ PC|🟦 PlayStation|🟩 Xbox|🟥 Switch|📱 Mobile|🥽 VR|🕹️ Rétro"),
 "Passions": L("🎨 Artiste|🎵 Mélomane|📺 Otaku|📚 Lecteur|🍿 Cinéphile|📸 Photographe|🍳 Cuisinier|⚽ Sportif|💻 Codeur|✈️ Voyageur|🐶 Ami des chiens|🐱 Ami des chats|🚘 Fan d'autos|✍️ Écrivain|🎤 Chanteur|💃 Danseur"),
 "Notifications": L("🔔 Events|🎁 Giveaways|📣 Annonces|🆕 Nouveautés|🤝 Partenariats|🔴 Lives|📊 Sondages|🎬 Soirées film|🏆 Tournois"),
 "Couleurs": L("❤️ Rouge|🧡 Orange|💛 Jaune|💚 Vert|💙 Bleu|💜 Violet|🖤 Noir|🤍 Blanc|🩷 Rose|🩵 Cyan"),
 "Personnalité": L("😂 Rigolo|😴 Dormeur|🦉 Couche-tard|🐓 Lève-tôt|🤫 Discret|🗣️ Pipelette|😎 Chill|🤓 Intello|😈 Farceur|🥰 Gentil|🧠 Stratège|🤡 Clown|🐢 Toujours en retard|⚡ Hyperactif|🫠 Fatigué"),
 "Inutiles": L("🥔 Patate|🍞 Mangeur de pain|🧦 Chaussette perdue|🦆 Canard officiel|🍍 Team pizza ananas|🚫 Anti pizza ananas|🥐 Team pain au chocolat|🥖 Team chocolatine|🧀 Fromage|🪑 Chaise|🐌 Escargot turbo|🛌 Pro de la sieste|📶 0 barre de wifi|🔋 1 % de batterie|🤷 Je sais pas|👀 Lurker|🍕 Pizza|🥑 Avocat sans diplôme|🦄 Licorne|🗿 Moaï|🐸 Grenouille|🌵 Cactus|🧃 Jus de pomme|🚽 Roi du trône"),
}

class Verif(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Je valide le règlement", emoji="✅", style=discord.ButtonStyle.success, custom_id="verif")
    async def ok(self, i, b):
        await i.response.defer(ephemeral=True)
        r = role(i.guild, "membre", "🌸 Membre")
        if not r or dangereux(r): return await i.followup.send("Rôle membre non configuré : préviens un admin.", ephemeral=True)
        await i.user.add_roles(r)
        await i.followup.send("Bienvenue ! 🌸", ephemeral=True)

# ---------------- RÔLES (boutons) ----------------
def au_choix(g):
    res = []
    for titre, noms in MENU.items():
        ids = D["menu"].get(str(g.id), {}).get(titre)
        l = [g.get_role(x) for x in ids] if ids else [discord.utils.get(g.roles, name=n) for n in noms]
        l = [r for r in l if r and not dangereux(r)][:25]
        if l: res.append((titre, l))
    return res

class Choix(ui.View):
    def __init__(self, membre, titre, roles):
        super().__init__(timeout=180)
        a = {r.id for r in membre.roles}
        s = ui.Select(placeholder=f"Rôles {titre}", min_values=0, max_values=len(roles),
                      options=[discord.SelectOption(label=r.name[:100], value=str(r.id), default=r.id in a) for r in roles])
        async def valider(i):
            await i.response.defer()
            for r in roles:
                await (i.user.add_roles if str(r.id) in s.values else i.user.remove_roles)(r)
            pris = ", ".join(r.name for r in roles if str(r.id) in s.values)
            await i.edit_original_response(embed=emb("✅ Rôles mis à jour", pris or "Aucun rôle"))
        s.callback = valider; self.add_item(s)

class Categories(ui.View):
    def __init__(self, guild):
        super().__init__(timeout=180)
        for titre, roles in au_choix(guild):
            bouton = ui.Button(label=titre, style=discord.ButtonStyle.secondary)
            async def ouvrir(i, titre=titre, roles=roles):
                await i.response.edit_message(embed=emb(f"🎭 {titre}", "Coche ou décoche tes rôles."), view=Choix(i.user, titre, roles))
            bouton.callback = ouvrir; self.add_item(bouton)

class PanneauRoles(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Choisir mes rôles", emoji="🎭", custom_id="p_roles", style=discord.ButtonStyle.primary)
    async def go(self, i, b):
        await i.response.send_message(embed=emb("🎭 Tes rôles", "Choisis une catégorie."), view=Categories(i.guild), ephemeral=True)

FICHIER = "/data/nova_data.json" if os.path.isdir("/data") else "nova_data.json"  # /data : conservé chez l'hébergeur
D = defaultdict(dict)
if os.path.exists(FICHIER):
    with open(FICHIER, encoding="utf-8") as f: D.update(json.load(f))
def save():
    with open(FICHIER, "w", encoding="utf-8") as f: json.dump(D, f, ensure_ascii=False)
def cle(g, u): return f"{g.id}-{u.id}"
def emb(t, d="", c=0xffb7c5): return discord.Embed(title=t, description=d, color=c)
def simple(nom): return " ".join(re.sub(r"[^a-zà-ÿ -]", "", nom.lower()).split())
def conf(g, nom): return D["cfg"].get(f"{g.id}-{nom}")
def role(g, usage, nom=None):
    """Rôle configuré par ID avec /config-role, sinon cherché par son nom."""
    return g.get_role(conf(g, f"role-{usage}") or 0) or (discord.utils.get(g.roles, name=nom) if nom else None)
def dangereux(r):
    p = r.permissions
    return r.is_default() or r.managed or any((p.administrator, p.manage_guild, p.manage_roles, p.manage_channels, p.ban_members,
                                               p.kick_members, p.manage_messages, p.moderate_members, p.manage_webhooks))
NIVEAU_ROLE = {"support":1, "animateur":1, "modo-test":2, "moderateur":3, "responsable":4, "admin":5, "fondateur":5}
GRADES = {"support":1, "animateur":1, "modérateur test":2, "modérateur":3, "responsable staff":4,
          "administrateur":5, "co-fondateur":5, "fondateur":5}
def niveau(m):
    if not isinstance(m, discord.Member): return 0
    if m.guild_permissions.administrator: return 5
    ids = {r.id for r in m.roles}
    return max([GRADES.get(simple(r.name), 0) for r in m.roles]
               + [n for u, n in NIVEAU_ROLE.items() if conf(m.guild, f"role-{u}") in ids], default=0)
def est_staff(m, support=False): return niveau(m) >= (1 if support else 2)
def salon(g, usage, nom=None):
    """Salon configuré par ID avec /config-salon, sinon cherché par son nom."""
    return g.get_channel(conf(g, usage) or 0) or (discord.utils.get(g.text_channels, name=nom) if nom else None)
async def log(g, titre, texte, fichier=None):
    c = salon(g, "logs", "🚨・logs")
    if c: await c.send(embed=emb(titre, texte[:4000], 0x5865f2), **({"file": fichier} if fichier else {}))

# ---------------- MESSAGES DU SERVEUR ----------------
MESSAGES = {
"règlement": ("📜 Règlement du serveur", """Bienvenue ! En restant ici, tu acceptes les règles suivantes.

**1. Respect** — Aucune insulte, moquerie, discrimination ou harcèlement, en public comme en privé.
**2. Spam** — Pas de messages répétés, de majuscules abusives ni de mentions inutiles.
**3. Publicité** — Interdite sans l'accord du staff, y compris en message privé.
**4. Contenu** — Rien de choquant, violent, sexuel ou illégal (messages, images, pseudos, avatars).
**5. Vie privée** — Ne partage jamais d'informations personnelles, les tiennes ou celles des autres.
**6. Vocal** — Pas de cris, de bruits forts ni d'enregistrement sans accord.
**7. Salons** — Poste chaque sujet dans le bon salon.
**8. Sécurité** — Ne clique pas sur les liens douteux. Le staff ne demandera jamais ton mot de passe.
**9. Staff** — Respecte ses décisions. Pour contester, ouvre un ticket.
**10. Discord** — Les conditions d'utilisation de Discord s'appliquent.

**Sanctions :** avertissement, puis muet (1 h au 3e avertissement), expulsion ou bannissement selon la gravité."""),
"annonces": ("📣 Annonces", "Ici sont publiées les informations importantes du serveur. Prends le rôle **📣 Annonces** pour les recevoir aussi en message privé."),
"nouveautés": ("🆕 Nouveautés", "Retrouve ici les nouveaux salons, rôles, fonctionnalités et changements du serveur."),
"partenariats": ("🤝 Partenariats", "Tu veux un partenariat ? Ouvre un ticket **Partenariat** en présentant ton serveur ou ton projet, son nombre de membres et ce que tu proposes."),
"présentations": ("🙋 Présente-toi", "Pseudo :\nJeux préférés :\nPassions :\nComment as-tu trouvé le serveur ?\n\nNe donne pas d'informations personnelles (nom complet, adresse, école, téléphone)."),
"recherche-joueurs": ("🎯 Recherche de joueurs", "Indique le **jeu**, la **plateforme**, le **mode**, le nombre de places et le salon vocal."),
"giveaways": ("🎁 Giveaways", "Clique sur **Participer** sous un giveaway. Les gagnants sont tirés au sort automatiquement à la fin."),
"suggestions": ("💡 Suggestions", "Utilise `/suggestion` pour proposer une idée. Les membres votent avec 👍 ou 👎 et le staff étudie les propositions."),
"commandes-bots": ("🤖 Commandes", "`/aide_membres` liste les commandes. Essaie `/daily`, `/rang`, `/classement`, `/pileface` ou `/rappel`."),
"sans-micro": ("🔇 Sans micro", "Écris ici quand tu es en vocal sans pouvoir parler."),
"staff-chat": ("🛡️ Guide du staff", "Reste calme et impartial. Préviens avant de sanctionner, donne toujours une raison et ne partage rien de ce salon. `!aide` liste les commandes."),
}

# ---------------- TICKETS ----------------
TYPES = {"Aide":"🙋", "Signalement":"🚨", "Partenariat":"🤝", "Candidature":"📝", "Autre":"❓"}
def proprio(c): return D["ticket_prop"].get(str(c.id))

async def transcript(c):
    lignes = [f"[{m.created_at:%d/%m %H:%M}] {m.author}: {m.clean_content} {' '.join(a.url for a in m.attachments)}"
              async for m in c.history(limit=None, oldest_first=True)]
    return discord.File(io.BytesIO("\n".join(lignes).encode()), f"{c.name}.txt")

async def fermer(c, par):
    uid = proprio(c)
    if not uid or c.name.startswith("ferme-"): return
    u = c.guild.get_member(uid)
    if u: await c.remove_user(u)
    await c.edit(name=c.name.replace("ticket-", "ferme-"))
    await mp(u, "🔒 Ticket fermé", f"Ton ticket sur **{c.guild.name}** a été fermé. Merci !")
    await c.send(embed=emb("🔒 Ticket fermé", f"Par {par.mention}"), view=Ferme())
    await log(c.guild, "🔒 Ticket fermé", f"{c.name} par {par}", await transcript(c))

class Motif(ui.Modal):
    raison = ui.TextInput(label="Explique ta demande", style=discord.TextStyle.paragraph, max_length=1000)
    def __init__(self, genre):
        super().__init__(title=f"Ticket {genre}"); self.genre = genre
    async def on_submit(self, i):
        await i.response.defer(ephemeral=True)
        g = i.guild
        parent = salon(g, "tickets") or i.channel
        if not isinstance(parent, discord.TextChannel):
            return await i.followup.send("Salon des tickets non configuré : préviens un admin.", ephemeral=True)
        for c in parent.threads:
            if proprio(c) == i.user.id and c.name.startswith("ticket-"):
                return await i.followup.send(f"Tu as déjà un ticket : {c.mention}", ephemeral=True)
        n = D["tickets"].get(str(g.id), 0) + 1; D["tickets"][str(g.id)] = n; save()
        c = await parent.create_thread(name=f"ticket-{n:04}", type=discord.ChannelType.private_thread, invitable=False)
        D["ticket_prop"][str(c.id)] = i.user.id; save()
        await c.add_user(i.user)
        sup = role(g, "support", "🎫 Support")
        e = emb(f"{TYPES[self.genre]} {self.genre}", self.raison.value)
        await c.send(f"{i.user.mention} {sup.mention if sup else ''}", embed=e, view=Actions())
        await log(g, "🎫 Ticket ouvert", f"{c.mention} par {i.user} ({self.genre})")
        await i.followup.send(f"Ton ticket : {c.mention}", ephemeral=True)

class TypeTicket(ui.View):
    def __init__(self): super().__init__(timeout=180)
    @ui.select(placeholder="Type de demande", options=[discord.SelectOption(label=k, emoji=v) for k, v in TYPES.items()])
    async def choix(self, i, s): await i.response.send_modal(Motif(s.values[0]))

class Panneau(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Ouvrir un ticket", emoji="🎫", custom_id="p_ticket", style=discord.ButtonStyle.primary)
    async def go(self, i, b):
        await i.response.send_message("Quel est le sujet ?", view=TypeTicket(), ephemeral=True)

PANNEAUX = {
    "tickets": ("🎫 Support", "Besoin d'aide, un problème à signaler, un partenariat ou une candidature ?\n\n**1.** Clique sur **Ouvrir un ticket**\n**2.** Choisis le sujet\n**3.** Explique ta demande\n\nUn fil privé est ouvert, visible par toi et le staff. Un seul ticket ouvert à la fois. Les conversations sont enregistrées dans les logs du staff.", Panneau),
    "roles": ("🎭 Choisis tes rôles", "Personnalise ton profil : jeux, plateformes, passions, notifications, couleurs, personnalité et rôles pour le fun.\n\nClique sur le bouton, choisis une catégorie puis coche ce que tu veux. Décoche un rôle pour le retirer.", PanneauRoles),
    "verification": ("✅ Vérification", "Bienvenue ! Pour voir tous les salons :\n\n**1.** Lis le salon règlement\n**2.** Clique sur le bouton ci-dessous\n\nEn cliquant, tu confirmes accepter le règlement.", Verif),
}
async def poster(salon_, nom):
    titre, texte, vue = PANNEAUX[nom]
    await salon_.send(embed=emb(titre, texte), view=vue())

class Actions(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Prendre en charge", emoji="🙋", custom_id="t_claim", style=discord.ButtonStyle.success)
    async def claim(self, i, b):
        if not est_staff(i.user, True): return await i.response.send_message("Réservé au staff.", ephemeral=True)
        await i.response.send_message(f"🙋 Ticket pris en charge par {i.user.mention}")
    @ui.button(label="Fermer", emoji="🔒", custom_id="t_close", style=discord.ButtonStyle.danger)
    async def close(self, i, b):
        await i.response.send_message("Fermeture…", ephemeral=True); await fermer(i.channel, i.user)

class Ferme(ui.View):
    def __init__(self): super().__init__(timeout=None)
    async def interaction_check(self, i):
        if est_staff(i.user, True): return True
        await i.response.send_message("Réservé au staff.", ephemeral=True); return False
    @ui.button(label="Rouvrir", emoji="🔓", custom_id="t_open")
    async def rouvrir(self, i, b):
        await i.response.defer()
        u = i.guild.get_member(proprio(i.channel))
        if u: await i.channel.add_user(u)
        await i.channel.edit(name=i.channel.name.replace("ferme-", "ticket-"))
        await i.followup.send("🔓 Ticket rouvert", view=Actions())
    @ui.button(label="Transcript", emoji="📄", custom_id="t_trans")
    async def trans(self, i, b):
        await i.response.defer(ephemeral=True)
        await i.followup.send(file=await transcript(i.channel), ephemeral=True)
    @ui.button(label="Archiver", emoji="🗄️", custom_id="t_del", style=discord.ButtonStyle.danger)
    async def archiver(self, i, b):
        await i.response.send_message("Ticket archivé.")
        await i.channel.edit(archived=True, locked=True)

# ---------------- GIVEAWAYS ----------------
class Participer(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Participer", emoji="🎉", custom_id="gw", style=discord.ButtonStyle.primary)
    async def go(self, i, b):
        g = D["gw"].get(str(i.message.id))
        if not g or g["fini"]: return await i.response.send_message("Terminé.", ephemeral=True)
        if i.user.id not in g["p"]: g["p"].append(i.user.id); save()
        await i.response.send_message(f"Tu participes ! ({len(g['p'])} inscrits)", ephemeral=True)

async def tirer(mid):
    g = D["gw"][mid]; c = bot.get_channel(g["salon"])
    gagnants = random.sample(g["p"], min(g["n"], len(g["p"])))
    g["fini"] = True; save()
    if c: await c.send(f"🎉 **{g['lot']}** : " + (", ".join(f"<@{x}>" for x in gagnants) or "aucun participant"))

@tasks.loop(seconds=15)
async def horloge():
    for mid, g in list(D["gw"].items()):
        if not g["fini"] and time.time() >= g["fin"]: await tirer(mid)

@horloge.before_loop
async def attendre(): await bot.wait_until_ready()

# ---------------- BOT ----------------
class Matsue(commands.Bot):
    async def setup_hook(self):
        for v in [Verif(), PanneauRoles(), Panneau(), Actions(), Ferme(), Participer(), BoutonPerm(), PanneauAbsence()]: self.add_view(v)
        horloge.start(); verif_fideles.start(); veille_tiktok.start(); veille_raid.start()
    async def on_ready(self):
        for g in self.guilds:
            self.tree.copy_global_to(guild=g); await self.tree.sync(guild=g)
        print("Matsue est prêt")

intents = discord.Intents.default(); intents.members = True; intents.message_content = True; intents.presences = True
bot = Matsue(command_prefix="!", intents=intents, help_command=None,
           allowed_mentions=discord.AllowedMentions(everyone=False, roles=True))

# ---------------- COMMANDES STAFF (!) ----------------
def staff(support=False):
    return commands.check(lambda ctx: ctx.guild is not None)

NIVEAUX = {}
for _n, _noms in {1: "claim close add remove rename giveaway reroll aide",
                  2: "warn warns mute unmute clear slowmode snipe vmove vkick",
                  3: "kick unwarn lock unlock nick say embed dm hide show",
                  4: "ban unban softban clearwarns annonce everyone",
                  5: "addrole removerole massrole dmall"}.items():
    for _c in _noms.split(): NIVEAUX[_c] = _n
VOCAL = {"pv", "unpv", "inviter", "virer", "limite", "vocal"}

def acces(ctx):
    nom = ctx.command.name
    if nom in VOCAL: return ctx.guild is not None and (peut_pv(ctx.author) or niveau(ctx.author) >= 3)
    if nom == "mute" and a_perm3(ctx.author): return True
    if nom in NIVEAUX: return niveau(ctx.author) >= NIVEAUX[nom]
    return ctx.interaction is not None or niveau(ctx.author) >= 1  # "!" réservé au staff

async def mp(u, titre, texte):
    try: await u.send(embed=emb(titre, texte[:4000]))
    except (discord.HTTPException, AttributeError): pass
sanctionnes = set()
async def prevenir(ctx, m, titre, raison=""):
    await mp(m, titre, f"Serveur : **{ctx.guild.name}**" + (f"\nRaison : {raison}" if raison else ""))

def duree(t):
    m = re.fullmatch(r"(\d+)([smhj])", t)
    if not m: raise commands.BadArgument("Durée : 30s, 10m, 2h ou 1j")
    return int(m[1]) * {"s":1, "m":60, "h":3600, "j":86400}[m[2]]
def verifier(ctx, m):
    if m == ctx.guild.owner or m == ctx.guild.me or (ctx.author != ctx.guild.owner and m.top_role >= ctx.author.top_role):
        raise commands.BadArgument("Tu ne peux pas agir sur ce membre.")
async def ok(ctx, texte, journal=True):
    await ctx.send(embed=emb("✅ Fait", texte, 0x2ecc71))
    if journal: await log(ctx.guild, f"🛡️ !{ctx.command}", f"{ctx.author} : {texte}")

@bot.hybrid_command()
@staff()
async def ban(ctx, m: discord.Member, *, raison="Aucune"):
    verifier(ctx, m); sanctionnes.add(m.id); await prevenir(ctx, m, "🔨 Tu as été banni", raison); await m.ban(reason=raison); await ok(ctx, f"{m} banni. Raison : {raison}")
@bot.hybrid_command()
@staff()
async def unban(ctx, user_id: str):
    if not user_id.isdigit(): raise commands.BadArgument("ID invalide.")
    await ctx.guild.unban(discord.Object(int(user_id))); await ok(ctx, f"{user_id} débanni")
@bot.hybrid_command()
@staff()
async def kick(ctx, m: discord.Member, *, raison="Aucune"):
    verifier(ctx, m); sanctionnes.add(m.id); await prevenir(ctx, m, "👢 Tu as été expulsé", raison); await m.kick(reason=raison); await ok(ctx, f"{m} expulsé. Raison : {raison}")
@bot.hybrid_command()
@staff()
async def mute(ctx, m: discord.Member, temps="10m", *, raison="Aucune"):
    s = min(duree(temps), 28*86400)
    if niveau(ctx.author) >= 2: verifier(ctx, m)
    else:  # citoyen Perm 3 : mute limité
        if m.bot or m == ctx.author or m == ctx.guild.owner or niveau(m) > 0:
            raise commands.BadArgument("Tu ne peux pas mute ce membre.")
        if m.is_timed_out(): raise commands.BadArgument("Ce membre est déjà muet.")
        reste = attente.get(cle(ctx.guild, ctx.author), 0) + 600 - time.time()
        if reste > 0: raise commands.BadArgument(f"Attends encore {int(reste // 60) + 1} min.")
        if s > 600: s, temps = 600, "10m"
        attente[cle(ctx.guild, ctx.author)] = time.time()
        raison = f"{raison} (Perm 3 : {ctx.author.display_name})"
    await m.timeout(dt.timedelta(seconds=s), reason=raison); await prevenir(ctx, m, f"🔇 Tu es muet pendant {temps}", raison); await ok(ctx, f"{m.mention} muet {temps}. Raison : {raison}")
@bot.hybrid_command()
@staff()
async def unmute(ctx, m: discord.Member):
    verifier(ctx, m); await m.timeout(None); await prevenir(ctx, m, "🔊 Tu peux de nouveau parler"); await ok(ctx, f"{m.mention} peut reparler")
@bot.hybrid_command()
@staff()
async def warn(ctx, m: discord.Member, *, raison="Aucune"):
    verifier(ctx, m); l = D["warns"].setdefault(cle(ctx.guild, m), []); l.append(raison); save()
    await prevenir(ctx, m, f"⚠️ Avertissement n°{len(l)}", raison)
    await ok(ctx, f"{m.mention} averti ({len(l)}) : {raison}")
    if len(l) == 3: await m.timeout(dt.timedelta(hours=1)); await ctx.send("⏳ 3 avertissements : muet 1 h"); await prevenir(ctx, m, "🔇 Tu es muet pendant 1 h", "3 avertissements")
@bot.hybrid_command()
@staff()
async def warns(ctx, m: discord.Member):
    l = D["warns"].get(cle(ctx.guild, m), [])
    await ctx.send(embed=emb(f"⚠️ Avertissements de {m}", "\n".join(f"{n}. {r}" for n, r in enumerate(l, 1)) or "Aucun"))
@bot.hybrid_command()
@staff()
async def unwarn(ctx, m: discord.Member):
    l = D["warns"].get(cle(ctx.guild, m), [])
    if l: l.pop(); save()
    await prevenir(ctx, m, "✅ Un avertissement t'a été retiré")
    await ok(ctx, f"Il reste {len(l)} avertissement(s) à {m}")
@bot.hybrid_command()
@staff()
async def clear(ctx, n: int = 10):
    extra = 0 if ctx.interaction else 1
    total = len(await ctx.channel.purge(limit=max(1, min(n, 100)) + extra)) - extra
    await ctx.send(f"🧹 {total} messages supprimés", delete_after=5)
    await log(ctx.guild, "🧹 clear", f"{ctx.author} : {total} dans {ctx.channel}")
async def ecrire(ctx, valeur):
    for r in (ctx.guild.default_role, role(ctx.guild, "membre", "🌸 Membre")):
        if r:
            o = ctx.channel.overwrites_for(r); o.send_messages = valeur
            await ctx.channel.set_permissions(r, overwrite=o)
@bot.hybrid_command()
@staff()
async def lock(ctx): await ecrire(ctx, False); await ok(ctx, "🔒 Salon verrouillé")
@bot.hybrid_command()
@staff()
async def unlock(ctx): await ecrire(ctx, None); await ok(ctx, "🔓 Salon déverrouillé")
@bot.hybrid_command()
@staff()
async def slowmode(ctx, s: int = 0):
    await ctx.channel.edit(slowmode_delay=max(0, min(s, 21600))); await ok(ctx, f"Mode lent : {s} s")
@bot.hybrid_command()
@staff()
async def nick(ctx, m: discord.Member, *, nom=None):
    verifier(ctx, m); await m.edit(nick=nom); await ok(ctx, f"Pseudo de {m} changé")
def role_permis(ctx, r):
    if ctx.author != ctx.guild.owner and r >= ctx.author.top_role: raise commands.BadArgument("Ce rôle est trop haut pour toi.")
@bot.hybrid_command()
@staff()
async def addrole(ctx, m: discord.Member, *, r: discord.Role):
    role_permis(ctx, r); await m.add_roles(r); await ok(ctx, f"{r.name} donné à {m}")
@bot.hybrid_command()
@staff()
async def removerole(ctx, m: discord.Member, *, r: discord.Role):
    role_permis(ctx, r); await m.remove_roles(r); await ok(ctx, f"{r.name} retiré à {m}")
@bot.hybrid_command()
@staff()
async def say(ctx, *, texte): await publier(ctx, content=texte, allowed_mentions=discord.AllowedMentions.none())
@bot.hybrid_command(name="embed")
@staff()
async def embed_(ctx, titre, *, texte): await publier(ctx, embed=emb(titre, texte))
@bot.hybrid_command()
@staff()
async def giveaway(ctx, temps, gagnants: int, *, lot):
    fin = int(time.time()) + duree(temps)
    m = await ctx.send(embed=emb(f"🎁 {lot}", f"Gagnants : {gagnants}\nFin <t:{fin}:R>"), view=Participer())
    D["gw"][str(m.id)] = {"salon": ctx.channel.id, "fin": fin, "n": max(1, gagnants), "lot": lot, "p": [], "fini": False}; save()
@bot.hybrid_command()
@staff()
async def reroll(ctx, message_id: str):
    g = D["gw"].get(message_id)
    if not g or bot.get_channel(g["salon"]).guild != ctx.guild: raise commands.BadArgument("Giveaway introuvable.")
    await tirer(message_id)

def en_ticket(ctx):
    if not proprio(ctx.channel): raise commands.BadArgument("À utiliser dans un ticket.")
@bot.hybrid_command()
@staff(True)
async def claim(ctx): en_ticket(ctx); await ok(ctx, f"Ticket pris en charge par {ctx.author.mention}")
@bot.hybrid_command()
@staff(True)
async def close(ctx): en_ticket(ctx); await fermer(ctx.channel, ctx.author)
@bot.hybrid_command()
@staff(True)
async def add(ctx, m: discord.Member):
    en_ticket(ctx); await ctx.channel.add_user(m); await ok(ctx, f"{m.mention} ajouté")
@bot.hybrid_command()
@staff(True)
async def remove(ctx, m: discord.Member):
    en_ticket(ctx); await ctx.channel.remove_user(m); await ok(ctx, f"{m.mention} retiré")
@bot.hybrid_command()
@staff(True)
async def rename(ctx, *, nom):
    en_ticket(ctx); prefixe = ctx.channel.name.split("-")[0]
    await ctx.channel.edit(name=f"{prefixe}-{nom}"); await ok(ctx, f"Renommé : {nom}")
@bot.hybrid_command()
@staff(True)
async def aide(ctx):
    n = niveau(ctx.author)
    titres = {1:"🎫 Support et animation", 2:"🧪 Modérateur Test", 3:"🛡️ Modérateur", 4:"🔱 Responsable Staff", 5:"👑 Administration"}
    e = emb("📖 Tes commandes", "Utilisables avec `!` ou `/`")
    for k, t in titres.items():
        if k <= n: e.add_field(name=t, value=" ".join(f"`!{c}`" for c, v in NIVEAUX.items() if v == k), inline=False)
    if peut_pv(ctx.author) or n >= 3: e.add_field(name="🔐 Vocal privé", value=" ".join(f"`!{c}`" for c in sorted(VOCAL)), inline=False)
    await ctx.send(embed=e)

# ---------------- COMMANDES EN PLUS (! et /) ----------------
async def publier(ctx, **contenu):
    await ctx.channel.send(**contenu)
    if ctx.interaction: await ctx.send("✅ Envoyé")
    else: await ctx.message.delete()

@bot.before_invoke
async def patienter(ctx):
    if ctx.interaction: await ctx.defer(ephemeral=ctx.command.name in ("clear", "say", "embed", "snipe", "dm", "dmall"))

class Confirmer(ui.View):
    def __init__(self, auteur):
        super().__init__(timeout=60); self.auteur = auteur; self.ok = False
    async def interaction_check(self, i): return i.user.id == self.auteur.id
    @ui.button(label="Confirmer", style=discord.ButtonStyle.success)
    async def oui(self, i, b): self.ok = True; await i.response.defer(); self.stop()
    @ui.button(label="Annuler", style=discord.ButtonStyle.danger)
    async def non(self, i, b): await i.response.defer(); self.stop()

envois = set()
@bot.hybrid_command(description="MP aux membres abonnés (rôle Annonces)")
@staff()
async def dmall(ctx, *, message: str):
    if not ctx.author.guild_permissions.administrator: raise commands.BadArgument("Réservé aux administrateurs.")
    abonnes = role(ctx.guild, "annonces", "📣 Annonces")
    cibles = [m for m in (abonnes.members if abonnes else []) if not m.bot]
    if not cibles: raise commands.BadArgument("Aucun membre n'a le rôle 📣 Annonces.")
    if ctx.guild.id in envois: raise commands.BadArgument("Un envoi est déjà en cours.")
    v = Confirmer(ctx.author)
    await ctx.send(embed=emb("📨 Confirmer l'envoi", f"{len(cibles)} abonné(s)\n\n{message[:1500]}"), view=v)
    await v.wait()
    if not v.ok or ctx.guild.id in envois: return await ctx.send("Annulé.")
    envois.add(ctx.guild.id); recu = 0
    try:
        await ctx.channel.send(f"📨 Envoi en cours à {len(cibles)} membre(s)…")
        e = emb(f"📣 {ctx.guild.name}", message[:3900])
        e.set_footer(text="Pour ne plus recevoir ces messages, retire le rôle Annonces.")
        for m in cibles:
            try: await m.send(embed=e); recu += 1
            except discord.HTTPException: pass
            await asyncio.sleep(2)
    finally: envois.discard(ctx.guild.id)
    await ctx.channel.send(f"✅ {recu}/{len(cibles)} messages envoyés")
    await log(ctx.guild, "📨 dmall", f"{ctx.author} : {message}")

@bot.hybrid_command(description="MP à un membre")
@staff()
async def dm(ctx, m: discord.Member, *, message: str):
    try: await m.send(embed=emb(f"✉️ Staff de {ctx.guild.name}", message))
    except discord.Forbidden: raise commands.BadArgument("Ses MP sont fermés.")
    await ok(ctx, f"MP envoyé à {m}")

@bot.hybrid_command(description="Publier une annonce")
@staff()
async def annonce(ctx, salon_cible: discord.TextChannel, *, message: str):
    await salon_cible.send(embed=emb("📣 Annonce", message)); await ok(ctx, f"Annonce publiée dans {salon_cible.mention}")

@bot.hybrid_command(description="Donner un rôle à tous")
@staff()
async def massrole(ctx, *, r: discord.Role):
    role_permis(ctx, r); p = r.permissions
    if p.administrator or p.manage_guild or p.manage_roles or p.ban_members or p.kick_members or p.manage_channels:
        raise commands.BadArgument("Rôle trop puissant pour un don massif.")
    await ctx.send("⏳ Attribution en cours…"); total = 0
    for m in ctx.guild.members:
        if not m.bot and r not in m.roles: await m.add_roles(r); total += 1
    await ctx.channel.send(f"✅ {r.name} donné à {total} membre(s)")

@bot.hybrid_command(description="Expulser et effacer les messages récents")
@staff()
async def softban(ctx, m: discord.Member, *, raison: str = "Aucune"):
    verifier(ctx, m); sanctionnes.add(m.id); await prevenir(ctx, m, "👢 Tu as été expulsé", raison); await m.ban(reason=raison, delete_message_seconds=86400); await ctx.guild.unban(m)
    await ok(ctx, f"{m} expulsé et messages effacés (24 h)")
@bot.hybrid_command(description="Effacer tous les avertissements")
@staff()
async def clearwarns(ctx, m: discord.Member):
    D["warns"].pop(cle(ctx.guild, m), None); save(); await prevenir(ctx, m, "✅ Tes avertissements ont été effacés"); await ok(ctx, f"Avertissements de {m} effacés")
async def visible(ctx, valeur):
    r = role(ctx.guild, "membre", "🌸 Membre") or ctx.guild.default_role
    o = ctx.channel.overwrites_for(r); o.view_channel = valeur; await ctx.channel.set_permissions(r, overwrite=o)
@bot.hybrid_command(description="Cacher ce salon")
@staff()
async def hide(ctx): await visible(ctx, False); await ok(ctx, "🙈 Salon caché")
@bot.hybrid_command(description="Réafficher ce salon")
@staff()
async def show(ctx): await visible(ctx, True); await ok(ctx, "👀 Salon visible")
@bot.hybrid_command(description="Déplacer tout un vocal")
@staff()
async def vmove(ctx, depuis: discord.VoiceChannel, vers: discord.VoiceChannel):
    l = list(depuis.members)
    for m in l: await m.move_to(vers)
    await ok(ctx, f"{len(l)} membre(s) déplacé(s) vers {vers.name}")
@bot.hybrid_command(description="Déconnecter un membre du vocal")
@staff()
async def vkick(ctx, m: discord.Member): verifier(ctx, m); await m.move_to(None); await ok(ctx, f"{m} déconnecté")

supprimes = {}
@bot.listen("on_message_delete")
async def memoriser(m):
    if m.guild and not m.author.bot: supprimes[m.channel.id] = (str(m.author), m.content)
@bot.hybrid_command(description="Dernier message supprimé")
@staff()
async def snipe(ctx):
    a, t = supprimes.get(ctx.channel.id, ("Personne", "Rien à afficher")); await ctx.send(embed=emb(f"🔎 {a}", t))

@bot.hybrid_command(description="Latence du bot")
async def ping(ctx): await ctx.send(f"🏓 {round(bot.latency*1000)} ms")
@bot.hybrid_command(description="Nombre de membres")
@commands.guild_only()
async def membercount(ctx): await ctx.send(f"👥 {ctx.guild.member_count} membres")
@bot.hybrid_command(description="Infos d'un rôle")
@commands.guild_only()
async def roleinfo(ctx, *, r: discord.Role): await ctx.send(embed=emb(r.name, f"{len(r.members)} membre(s)\nCouleur {r.colour}\nID {r.id}"))
@bot.hybrid_command(description="Infos du salon")
@commands.guild_only()
async def saloninfo(ctx): await ctx.send(embed=emb(f"#{ctx.channel.name}", f"ID {ctx.channel.id}\nCréé <t:{int(ctx.channel.created_at.timestamp())}:R>"))
@bot.hybrid_command(description="Me le rappeler (ex : 10m)")
async def rappel(ctx, temps: str, *, texte: str):
    s = duree(temps)
    if s > 86400: raise commands.BadArgument("24 h maximum.")
    await ctx.send(f"⏰ Rappel dans {temps}"); await asyncio.sleep(s)
    await ctx.channel.send(f"⏰ {ctx.author.mention} : {texte}", allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))

absents = {}
@bot.hybrid_command(description="Signaler une absence")
async def afk(ctx, *, raison: str = "Absent"):
    absents[ctx.author.id] = (raison, time.time()); await ctx.send(f"💤 AFK : {raison}", allowed_mentions=discord.AllowedMentions.none())
@bot.listen("on_message")
async def retour(msg):
    if msg.author.bot: return
    a = absents.get(msg.author.id)
    if a and time.time() - a[1] > 5:
        del absents[msg.author.id]; await msg.channel.send(f"👋 Bon retour {msg.author.mention}", delete_after=8)
    for m in msg.mentions:
        if m.id in absents: await msg.channel.send(f"💤 {m.display_name} est AFK : {absents[m.id][0]}", delete_after=10, allowed_mentions=discord.AllowedMentions.none())

@bot.event
async def on_command_error(ctx, err):
    if isinstance(err, commands.CommandNotFound): return
    if isinstance(err, commands.CheckFailure): texte = "Tu n'as pas le niveau pour cette commande."
    elif isinstance(err, commands.MissingRequiredArgument): texte = f"Il manque : {err.param.name}"
    elif isinstance(err, commands.BadArgument): texte = str(err)
    else: texte = "Impossible (vérifie les permissions et la position du rôle du bot)."; print(repr(err))
    await ctx.send(embed=emb("❌ Erreur", texte, 0xe74c3c))

# ---------------- COMMANDES / ----------------
def admin(f): return ac.default_permissions(administrator=True)(ac.guild_only()(f))
async def rep(i, titre, texte="", prive=False): await i.response.send_message(embed=emb(titre, texte), ephemeral=prive)

@bot.tree.command(name="panel", description="Poster un panneau dans ce salon")
@admin
@ac.choices(nom=[ac.Choice(name=x, value=x) for x in ("tickets", "roles", "verification")])
async def panel(i: discord.Interaction, nom: str):
    await i.response.defer(ephemeral=True); await poster(i.channel, nom)
    await i.followup.send("✅ Panneau posté", ephemeral=True)
SALONS = ["logs", "bienvenue", "depart", "absences", "tickets", "suggestions", "confessions", "confessions-logs", "tiktok"]
ROLES_CFG = ["membre", "annonces", "fidele", "perm3", "vocal-prive", "tiktok", *NIVEAU_ROLE]
def choix(liste): return [ac.Choice(name=x, value=x) for x in liste]
def lire_ids(texte): return [int(x) for x in re.findall(r"\d{15,21}", texte)]

@bot.tree.command(name="config-salon", description="Définir un salon existant avec son ID")
@admin
@ac.choices(usage=choix(SALONS))
@ac.rename(ident="id")
async def config_salon(i: discord.Interaction, usage: str, ident: str):
    ids = lire_ids(ident); c = i.guild.get_channel(ids[0]) if ids else None
    attendu = (discord.VoiceChannel, discord.StageChannel) if usage == "tiktok" else discord.TextChannel
    if not isinstance(c, attendu):
        return await rep(i, "❌ ID invalide", "Il faut un salon " + ("vocal." if usage == "tiktok" else "texte."), True)
    D["cfg"][f"{i.guild.id}-{usage}"] = c.id; save(); await rep(i, "⚙️ Configuré", f"{usage} → {c.mention}", True)

@bot.tree.command(name="config-role", description="Définir un rôle existant avec son ID")
@admin
@ac.choices(usage=choix(ROLES_CFG))
@ac.rename(ident="id")
async def config_role(i: discord.Interaction, usage: str, ident: str):
    ids = lire_ids(ident); r = i.guild.get_role(ids[0]) if ids else None
    if not r: return await rep(i, "❌ ID invalide", "Aucun rôle avec cet ID.", True)
    if usage in ("membre", "fidele", "perm3") and dangereux(r):
        return await rep(i, "❌ Rôle trop puissant", "Ce rôle serait donné automatiquement : refusé.", True)
    if usage in NIVEAU_ROLE and i.user.id != i.guild.owner_id:
        return await rep(i, "❌ Impossible", "Seul le propriétaire configure les rôles staff.", True)
    D["cfg"][f"{i.guild.id}-role-{usage}"] = r.id; save(); await rep(i, "⚙️ Configuré", f"{usage} → {r.mention}", True)

@bot.tree.command(name="config-menu", description="Rôles au choix d'une catégorie (IDs séparés par des espaces)")
@admin
@ac.choices(categorie=choix(MENU))
async def config_menu(i: discord.Interaction, categorie: str, ids: str):
    l = [x for x in lire_ids(ids) if (r := i.guild.get_role(x)) and not dangereux(r)][:25]
    if not l: return await rep(i, "❌ Aucun rôle valide", "Vérifie les IDs (les rôles puissants sont refusés).", True)
    D["menu"].setdefault(str(i.guild.id), {})[categorie] = l; save()
    await rep(i, f"⚙️ {categorie}", " ".join(f"<@&{x}>" for x in l), True)

@bot.tree.command(name="config-voir", description="Voir la configuration")
@admin
async def config_voir(i: discord.Interaction):
    g = i.guild
    l = [f"Salon {u} : " + (f"<#{conf(g, u)}>" if conf(g, u) else "—") for u in SALONS]
    l += [f"Rôle {u} : " + (f"<@&{conf(g, f'role-{u}')}>" if conf(g, f"role-{u}") else "—") for u in ROLES_CFG]
    l += [f"TikTok : {conf(g, 'tiktok-pseudo') or '—'}", f"Protection anti-raid : {'activée' if conf(g, 'protection') else 'désactivée'}"]
    await rep(i, "⚙️ Configuration", "\n".join(l), True)

@bot.tree.command(name="message", description="Poster un message tout prêt dans ce salon")
@admin
@ac.choices(nom=choix(MESSAGES))
async def message_pret(i: discord.Interaction, nom: str):
    await i.response.defer(ephemeral=True); await i.channel.send(embed=emb(*MESSAGES[nom]))
    await i.followup.send("✅ Posté", ephemeral=True)

@bot.tree.command(name="config-bienvenue", description="Message d'accueil ({membre} = mention)")
@admin
async def config_msg(i: discord.Interaction, message: str):
    D["cfg"][f"{i.guild.id}-msg"] = message; save(); await rep(i, "⚙️ Message enregistré", message, True)
@bot.tree.command(description="Activer la protection liens et spam")
@admin
async def automod(i: discord.Interaction, liens: bool, spam: bool):
    D["cfg"][f"{i.guild.id}-liens"] = liens; D["cfg"][f"{i.guild.id}-spam"] = spam; save()
    await rep(i, "🛡️ Automod", f"Anti-liens : {'oui' if liens else 'non'}\nAnti-spam : {'oui' if spam else 'non'}", True)
@bot.tree.command(name="mot-interdit", description="Ajouter ou retirer un mot interdit")
@admin
async def mot(i: discord.Interaction, mot: str):
    l = D["cfg"].setdefault(f"{i.guild.id}-mots", []); m = mot.lower()
    l.remove(m) if m in l else l.append(m); save()
    await rep(i, "🚫 Liste mise à jour", f"{len(l)} mot(s) interdit(s)", True)

@bot.tree.command(description="Liste des commandes")
async def aide_membres(i: discord.Interaction):
    await rep(i, "📖 Commandes", " ".join(f"`/{c.name}`" for c in bot.tree.get_commands()), True)
@bot.tree.command(description="Ton niveau")
@ac.guild_only()
async def rang(i: discord.Interaction, membre: discord.Member = None):
    m = membre or i.user; x = D["xp"].get(cle(i.guild, m), 0)
    await rep(i, f"📈 {m.display_name}", f"Niveau {int((x/100)**.5)} • {x} XP")
@bot.tree.command(description="Top 10 XP")
@ac.guild_only()
async def classement(i: discord.Interaction):
    l = sorted(((v, k) for k, v in D["xp"].items() if k.startswith(f"{i.guild.id}-")), reverse=True)[:10]
    await rep(i, "🏆 Classement", "\n".join(f"{n}. <@{k.split('-')[1]}> — {v} XP" for n, (v, k) in enumerate(l, 1)) or "Vide")
@bot.tree.command(description="Ton argent")
@ac.guild_only()
async def solde(i: discord.Interaction): await rep(i, "💰 Solde", f"{D['money'].get(cle(i.guild, i.user), 0)} pièces")
@bot.tree.command(description="Récompense quotidienne")
@ac.guild_only()
async def daily(i: discord.Interaction):
    k = cle(i.guild, i.user); reste = D["daily"].get(k, 0) + 86400 - time.time()
    if reste > 0: return await rep(i, "⏳ Patience", f"Reviens dans {int(reste//3600)} h", True)
    D["daily"][k] = time.time(); D["money"][k] = D["money"].get(k, 0) + 100; save(); await rep(i, "🎁 Daily", "+100 pièces")
@bot.tree.command(description="Donner des pièces")
@ac.guild_only()
async def payer(i: discord.Interaction, membre: discord.Member, montant: ac.Range[int, 1]):
    a, b = cle(i.guild, i.user), cle(i.guild, membre)
    if membre.bot or D["money"].get(a, 0) < montant: return await rep(i, "❌ Impossible", "Solde insuffisant ou bot", True)
    D["money"][a] -= montant; D["money"][b] = D["money"].get(b, 0) + montant; save()
    await rep(i, "💸 Paiement", f"{montant} pièces pour {membre.mention}")
@bot.tree.command(description="Proposer une idée")
@ac.guild_only()
async def suggestion(i: discord.Interaction, idee: str):
    c = salon(i.guild, "suggestions", "💡・suggestions") or i.channel
    m = await c.send(embed=emb(f"💡 Idée de {i.user.display_name}", idee))
    for e in "👍👎": await m.add_reaction(e)
    await rep(i, "✅ Envoyée", prive=True)
@bot.tree.command(description="Créer un sondage")
async def sondage(i: discord.Interaction, question: str):
    await rep(i, "📊 Sondage", question); m = await i.original_response()
    for e in "✅❌": await m.add_reaction(e)
@bot.tree.command(description="Infos d'un membre")
@ac.guild_only()
async def userinfo(i: discord.Interaction, membre: discord.Member = None):
    m = membre or i.user
    await rep(i, f"👤 {m}", f"Arrivé <t:{int(m.joined_at.timestamp())}:R>\nCompte créé <t:{int(m.created_at.timestamp())}:R>\n{len(m.roles)-1} rôles")
@bot.tree.command(description="Infos du serveur")
@ac.guild_only()
async def serveur(i: discord.Interaction):
    g = i.guild; await rep(i, f"🏯 {g.name}", f"{g.member_count} membres\n{len(g.channels)} salons\n{len(g.roles)} rôles")
@bot.tree.command(description="Voir un avatar")
async def avatar(i: discord.Interaction, membre: discord.User = None):
    m = membre or i.user
    await i.response.send_message(embed=emb(f"🖼️ {m.display_name}").set_image(url=m.display_avatar.url))
@bot.tree.command(description="Pile ou face")
async def pileface(i: discord.Interaction): await rep(i, "🪙 " + random.choice(["Pile", "Face"]))
@bot.tree.command(description="Lancer un dé")
async def de(i: discord.Interaction, faces: ac.Range[int, 2, 1000] = 6): await rep(i, f"🎲 {random.randint(1, faces)}")
@bot.tree.command(name="boule-magique", description="Pose une question")
async def boule(i: discord.Interaction, question: str):
    await rep(i, "🎱 " + random.choice(["Oui", "Non", "Peut-être", "Redemande plus tard"]), question)

# ---------------- RÔLE FIDÈLE (tag ou lien en statut) ----------------
def role_fidele(g):
    def plat(t): return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    return g.get_role(conf(g, "role-fidele") or 0) or next((r for r in g.roles if "fidele" in plat(r.name)), None)

def porte_tag(m):
    p = getattr(m, "primary_guild", None)
    return bool(p and p.identity_enabled and p.id == m.guild.id)

def lien_en_statut(m):
    code = D["cfg"].get(f"{m.guild.id}-invite")
    if not code: return False
    motif = rf"/\s*{re.escape(code)}(?![\w-])"
    # NFKC remet les polices stylisées en lettres normales
    return any(isinstance(a, discord.CustomActivity)
               and re.search(motif, unicodedata.normalize("NFKC", a.name or ""), re.I) for a in m.activities)

async def maj_fidele(m):
    fid = role_fidele(m.guild)
    if m.bot or not fid or dangereux(fid): return
    merite = porte_tag(m) or lien_en_statut(m)
    try:
        if merite and fid not in m.roles: await m.add_roles(fid, reason="Tag ou lien du serveur")
        # hors ligne, le statut est invisible : on ne retire rien
        elif not merite and fid in m.roles and m.status != discord.Status.offline:
            await m.remove_roles(fid, reason="Plus de tag ni de lien")
    except discord.HTTPException as e: print(f"Rôle fidèle impossible : {e}")

@bot.listen()
async def on_presence_update(avant, apres): await maj_fidele(apres)
@bot.listen("on_member_update")
async def fidele_membre(avant, apres): await maj_fidele(apres)
@bot.listen("on_user_update")
async def fidele_profil(avant, apres):
    for g in apres.mutual_guilds:
        m = g.get_member(apres.id)
        if m: await maj_fidele(m)
@bot.listen("on_member_join")
async def fidele_arrivee(m): await maj_fidele(m)

@tasks.loop(minutes=10)
async def verif_fideles():
    for g in bot.guilds:
        for m in g.members: await maj_fidele(m)
@verif_fideles.before_loop
async def attendre_fideles(): await bot.wait_until_ready()

@bot.tree.command(name="config-fidele", description="Lien d'invitation qui donne le rôle Fidèle")
@admin
async def config_fidele(i: discord.Interaction, lien: str):
    code = lien.strip().rstrip("/").split("/")[-1]
    D["cfg"][f"{i.guild.id}-invite"] = code; save()
    fid = role_fidele(i.guild)
    await rep(i, "💖 Rôle Fidèle", f"Lien suivi : discord.gg/{code}\n" + (f"Rôle : {fid.mention}" if fid else "⚠️ Fais /config-role fidele ID."), True)

# ---------------- VOCAUX PRIVÉS ----------------
def peut_pv(m): return any(simple(r.name) == "vocal privé" or r.id == conf(r.guild, "role-vocal-prive") for r in getattr(m, "roles", []))

def mon_vocal(ctx, libre=False):
    c = ctx.author.voice.channel if ctx.author.voice else None
    if not c: raise commands.BadArgument("Rejoins d'abord un salon vocal.")
    proprio_id = D["pv"].get(str(c.id))
    if libre and proprio_id in (None, ctx.author.id): return c
    if not libre and proprio_id and (proprio_id == ctx.author.id or niveau(ctx.author) >= 3): return c
    raise commands.BadArgument("Ce vocal est privé par quelqu'un d'autre." if proprio_id else "Ce vocal n'est pas privé : fais !pv.")

async def liberer(c):
    if D["pv"].pop(str(c.id), None) is None: return
    save()
    try:
        if c.category: await c.edit(sync_permissions=True, user_limit=0)
    except discord.HTTPException as e: print(f"Retrait PV impossible : {e}")

@bot.hybrid_command(description="Rendre ton vocal privé")
@staff()
async def pv(ctx):
    c = mon_vocal(ctx, libre=True)
    if c == ctx.guild.afk_channel: raise commands.BadArgument("Impossible sur le salon AFK.")
    o = c.overwrites
    for r in (ctx.guild.default_role, role(ctx.guild, "membre", "🌸 Membre")):
        if r:
            x = o.get(r, discord.PermissionOverwrite()); x.connect = False; o[r] = x
    for m in [ctx.author, ctx.guild.me, *c.members]:
        o[m] = discord.PermissionOverwrite(view_channel=True, connect=True)
    await c.edit(overwrites=o); D["pv"][str(c.id)] = ctx.author.id; save()
    await ctx.send(f"🔒 {c.name} est privé. `!inviter @membre` pour ajouter quelqu'un.")

@bot.hybrid_command(description="Rouvrir ton vocal")
@staff()
async def unpv(ctx):
    c = mon_vocal(ctx); await liberer(c); await ctx.send(f"🔓 {c.name} est de nouveau ouvert")

@bot.hybrid_command(description="Inviter dans ton vocal privé")
@staff()
async def inviter(ctx, m: discord.Member):
    c = mon_vocal(ctx); await c.set_permissions(m, view_channel=True, connect=True)
    await mp(m, "🔐 Invitation", f"{ctx.author.display_name} t'invite dans **{c.name}** ({ctx.guild.name}).")
    await ctx.send(f"✅ {m.display_name} peut rejoindre")

@bot.hybrid_command(description="Retirer quelqu'un de ton vocal privé")
@staff()
async def virer(ctx, m: discord.Member):
    c = mon_vocal(ctx)
    if m == ctx.author or niveau(m) > niveau(ctx.author): raise commands.BadArgument("Tu ne peux pas virer ce membre.")
    await c.set_permissions(m, connect=False)
    if m.voice and m.voice.channel == c: await m.move_to(None)
    await ctx.send(f"🚪 {m.display_name} retiré")

@bot.hybrid_command(description="Limiter les places")
@staff()
async def limite(ctx, places: int):
    c = mon_vocal(ctx); n = max(0, min(places, 99)); await c.edit(user_limit=n); await ctx.send(f"👥 Limite : {n or 'aucune'}")

@bot.hybrid_command(description="Aide des vocaux privés")
@staff()
async def vocal(ctx):
    await ctx.send(embed=emb("🔐 Vocal privé", "`!pv` `!unpv` `!inviter @membre` `!virer @membre` `!limite 5`\nLe privé s'enlève tout seul quand tu quittes le vocal."))

@bot.listen("on_voice_state_update")
async def quitter_pv(m, avant, apres):
    c = avant.channel
    if c and c != apres.channel and D["pv"].get(str(c.id)) == m.id: await liberer(c)

@bot.listen("on_ready")
async def nettoyer_pv():
    for cid, uid in list(D["pv"].items()):
        c = bot.get_channel(int(cid))
        if not c: D["pv"].pop(cid); save()
        elif uid not in [x.id for x in c.members]: await liberer(c)

bot.add_check(acces)

# ---------------- PERMS CITOYENS ----------------
attente = {}
def role_perm(g, n): return g.get_role(conf(g, f"role-perm{n}") or 0) or next((r for r in g.roles if re.search(rf"perm ?{n}\b", r.name.lower())), None)
def a_perm3(m): return any(re.search(r"perm ?3\b", r.name.lower()) or r.id == conf(r.guild, "role-perm3") for r in getattr(m, "roles", []))

class BoutonPerm(ui.View):
    def __init__(self): super().__init__(timeout=None)
    @ui.button(label="Obtenir la Perm 3", emoji="⭐", custom_id="p_perm3", style=discord.ButtonStyle.primary)
    async def prendre(self, i, b):
        requis = i.guild.get_role(D["cfg"].get(f"perm3-{i.message.id}") or 0)
        if D["cfg"].get(f"perm3-{i.message.id}") and requis not in i.user.roles:
            return await i.response.send_message("Il te manque le rôle requis.", ephemeral=True)
        r = role_perm(i.guild, 3)
        if not r or dangereux(r): return await i.response.send_message("Rôle Perm 3 non configuré.", ephemeral=True)
        try: await i.user.add_roles(r, reason="Bouton Perm 3")
        except discord.HTTPException:
            return await i.response.send_message("Impossible : le rôle du bot doit être au-dessus.", ephemeral=True)
        await i.response.send_message("⭐⭐⭐ Perm 3 obtenue ! `!mute @membre 5m raison` (10 min maximum, une fois toutes les 10 min).", ephemeral=True)

@bot.tree.command(name="panel-perm3", description="Poster le bouton Perm 3 dans ce salon")
@admin
async def panel_perm3(i: discord.Interaction, texte: str = "Clique pour obtenir la Perm 3. Tout abus peut entraîner son retrait.", role_requis: discord.Role = None):
    await i.response.defer(ephemeral=True)
    if not role_perm(i.guild, 3):
        return await i.followup.send("Configure d'abord le rôle : `/config-role perm3 ID`.", ephemeral=True)
    m = await i.channel.send(embed=emb("⭐⭐⭐ Perm 3", texte), view=BoutonPerm())
    if role_requis: D["cfg"][f"perm3-{m.id}"] = role_requis.id; save()
    await i.followup.send("✅ Bouton posté", ephemeral=True)

@bot.hybrid_command(description="Annonce avec @everyone")
@staff()
async def everyone(ctx, salon_cible: discord.TextChannel, *, message: str):
    await salon_cible.send("@everyone", embed=emb("📣 Annonce", message), allowed_mentions=discord.AllowedMentions(everyone=True))
    await ok(ctx, f"Annonce envoyée à tous dans {salon_cible.mention}")

# ---------------- ABSENCES DU STAFF ----------------
class FormAbsence(ui.Modal, title="Déclarer une absence"):
    debut = ui.TextInput(label="Date de départ (JJ/MM/AAAA)", max_length=10)
    fin = ui.TextInput(label="Date de retour (JJ/MM/AAAA)", max_length=10)
    motif = ui.TextInput(label="Motif", style=discord.TextStyle.paragraph, max_length=500)
    pseudo = ui.TextInput(label="Nom Discord", max_length=60)
    autre = ui.TextInput(label="Autre (remplaçant, disponibilité...)", style=discord.TextStyle.paragraph, required=False, max_length=500)
    def __init__(self, membre):
        super().__init__(); self.pseudo.default = membre.name
    async def on_submit(self, i):
        try: a, b = (dt.datetime.strptime(x.value.strip(), "%d/%m/%Y") for x in (self.debut, self.fin))
        except ValueError:
            return await i.response.send_message("Date invalide. Exemple : 05/01/2027. Reclique sur le bouton.", ephemeral=True)
        if b < a: return await i.response.send_message("Le retour doit être après le départ.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        e = emb("🗓️ Absence d'un membre du staff", i.user.mention, 0xf1c40f)
        for nom, val in (("Nom Discord", self.pseudo.value), ("Départ", self.debut.value), ("Retour", self.fin.value),
                         ("Durée", f"{(b - a).days + 1} jour(s)"), ("Motif", self.motif.value), ("Autre", self.autre.value or "Rien")):
            e.add_field(name=nom, value=val, inline=nom in ("Départ", "Retour", "Durée"))
        try:
            c = salon(i.guild, "absences", "🗓️・logs-absence"); await c.send(embed=e)
        except (discord.HTTPException, AttributeError):
            return await i.followup.send("Impossible d'envoyer dans le salon des absences. Préviens un admin.", ephemeral=True)
        await i.followup.send("✅ Ton absence a été enregistrée.", ephemeral=True)

class PanneauAbsence(ui.View):
    def __init__(self): super().__init__(timeout=None)
    async def interaction_check(self, i):
        if niveau(i.user) >= 1: return True
        await i.response.send_message("Réservé au staff.", ephemeral=True); return False
    @ui.button(label="Déclarer une absence", emoji="🗓️", custom_id="abs_go", style=discord.ButtonStyle.primary)
    async def go(self, i, b): await i.response.send_modal(FormAbsence(i.user))

@bot.tree.command(name="panel-absence", description="Poster le bouton d'absence dans ce salon")
@admin
async def panel_absence(i: discord.Interaction):
    await i.response.defer(ephemeral=True)
    logs = salon(i.guild, "absences", "🗓️・logs-absence")
    if not logs: return await i.followup.send("Configure d'abord : `/config-salon absences ID`.", ephemeral=True)
    await i.channel.send(embed=emb("🗓️ Absences du staff", "Tu vas être absent ? Clique sur le bouton et remplis le formulaire."), view=PanneauAbsence())
    await i.followup.send(f"✅ Bouton posté, les absences arrivent dans {logs.mention}.", ephemeral=True)

@bot.tree.command(name="test-fidele", description="Pourquoi ce membre a (ou pas) le rôle Fidèle")
@admin
async def test_fidele(i: discord.Interaction, membre: discord.Member):
    await i.response.defer(ephemeral=True)
    m = i.guild.get_member(membre.id) or membre
    fid, code = role_fidele(i.guild), D["cfg"].get(f"{i.guild.id}-invite")
    statut = next((a.name for a in m.activities if isinstance(a, discord.CustomActivity)), None)
    lignes = [f"{'✅' if code else '❌'} Lien configuré : {code or 'fais /config-fidele .gg/Natsumie'}",
              f"{'✅' if fid else '❌'} Rôle : {fid.name if fid else 'fais /config-role fidele ID'}",
              f"{'✅' if fid and i.guild.me.top_role > fid and i.guild.me.guild_permissions.manage_roles else '❌'} Le bot peut donner ce rôle",
              f"{'✅' if m.status != discord.Status.offline else '❌'} Membre visible (ni hors ligne ni invisible)",
              f"Statut lu : {statut or 'aucun'}",
              f"{'✅' if lien_en_statut(m) else '❌'} Lien trouvé · {'✅' if porte_tag(m) else '❌'} Tag porté"]
    await maj_fidele(m)
    await i.followup.send(embed=emb(f"💖 Test : {m.display_name}", "\n".join(lignes)), ephemeral=True)

# ---------------- ÉVÉNEMENTS ----------------
recents = defaultdict(lambda: deque(maxlen=5)); dernier_xp = {}
@bot.listen("on_message")
async def surveiller(msg):
    if msg.author.bot or not msg.guild: return
    g, u = msg.guild, msg.author; cfg = D["cfg"]
    if not est_staff(u, True):
        t = msg.content.lower(); raison = None
        if cfg.get(f"{g.id}-liens") and re.search(r"https?://|discord\.gg/", t): raison = "les liens sont interdits"
        if any(re.search(rf"\b{re.escape(x)}\b", t) for x in cfg.get(f"{g.id}-mots", [])): raison = "mot interdit"
        q = recents[cle(g, u)]; q.append(time.time())
        if cfg.get(f"{g.id}-spam") and len(q) == 5 and q[-1] - q[0] < 5: raison = "pas de spam"
        if raison:
            await msg.delete(); await msg.channel.send(f"⚠️ {u.mention}, {raison}.", delete_after=5)
            await mp(u, "⚠️ Message supprimé", f"Serveur : **{g.name}**\nRaison : {raison}")
            return await log(g, "🛡️ Automod", f"{u} : {raison}")
    k = cle(g, u)
    if time.time() - dernier_xp.get(k, 0) > 60:
        dernier_xp[k] = time.time(); avant = D["xp"].get(k, 0); D["xp"][k] = avant + 15; save()
        if int(((avant+15)/100)**.5) > int((avant/100)**.5):
            await msg.channel.send(f"🎉 {u.mention} passe niveau {int(((avant+15)/100)**.5)} !")

@bot.listen()
async def on_member_join(m):
    c = salon(m.guild, "bienvenue", "👋・bienvenue")
    if c: await c.send(D["cfg"].get(f"{m.guild.id}-msg", "🌸 Bienvenue {membre} ! Lis le règlement, valide la vérification, choisis tes rôles puis viens te présenter. Bon séjour parmi nous !").replace("{membre}", m.mention))
    await mp(m, f"🌸 Bienvenue sur {m.guild.name} !", "Lis le règlement, valide la vérification puis choisis tes rôles. Bon séjour !")
    await log(m.guild, "📥 Arrivée", str(m))
@bot.listen()
async def on_member_remove(m):
    c = salon(m.guild, "depart", "👋・bienvenue")
    if c: await c.send(f"👋 {m.display_name} a quitté le serveur.")
    if m.id in sanctionnes: sanctionnes.discard(m.id)
    else: await mp(m, "👋 À bientôt", f"Tu as quitté **{m.guild.name}**. Tu es le bienvenu quand tu veux.")
    await log(m.guild, "📤 Départ", str(m))
@bot.listen()
async def on_message_delete(m):
    if m.guild and not m.author.bot: await log(m.guild, "🗑️ Message supprimé", f"{m.author} dans {m.channel} : {m.content}")
@bot.listen()
async def on_message_edit(a, b):
    if a.guild and not a.author.bot and a.content != b.content:
        await log(a.guild, "✏️ Message modifié", f"{a.author} : {a.content} → {b.content}")
# ---------------- CONFESSIONS ----------------
dernieres_confessions = {}

@bot.tree.command(name="confession", description="Envoyer une confession anonyme")
@ac.guild_only()
async def confession(i: discord.Interaction, texte: ac.Range[str, 1, 1500]):
    g = i.guild; c = salon(g, "confessions")
    async def refus(t): await i.response.send_message(t, ephemeral=True)
    if not c: return await refus("Les confessions ne sont pas encore configurées.")
    reste = dernieres_confessions.get(cle(g, i.user), 0) + 120 - time.time()
    if reste > 0: return await refus(f"Attends encore {int(reste) + 1} s.")
    t = texte.lower()
    if re.search(r"https?://|discord\.gg/", t) or any(re.search(rf"\b{re.escape(x)}\b", t) for x in D["cfg"].get(f"{g.id}-mots", [])):
        return await refus("Les liens et les mots interdits ne sont pas acceptés.")
    dernieres_confessions[cle(g, i.user)] = time.time()
    await i.response.defer(ephemeral=True)
    n = D["confession"].get(str(g.id), 0) + 1; D["confession"][str(g.id)] = n; save()
    m = await c.send(embed=emb(f"🤫 Confession n°{n}", texte, 0x9b59b6))
    suivi = salon(g, "confessions-logs")
    if suivi: await suivi.send(embed=emb(f"Confession n°{n}", f"Auteur : {i.user.mention}\n{m.jump_url}"))
    await i.followup.send("✅ Envoyée. Les membres ne voient pas ton nom"
                          + (", mais le staff peut le retrouver en cas d'abus." if suivi else "."), ephemeral=True)

# ---------------- PUB TIKTOK ----------------
def lire_tiktok(url, liste):
    from yt_dlp import YoutubeDL
    options = {"quiet": True, "no_warnings": True, "noprogress": True, "extract_flat": liste, "playlistend": 10, "socket_timeout": 20}
    with YoutubeDL(options) as y: return y.extract_info(url, download=False)

async def pub_tiktok(g, live, lien, titre=""):
    c = salon(g, "tiktok")
    if not c: return False
    r = role(g, "tiktok")
    entete = "🔴 **LIVE en cours sur TikTok !**" if live else "🎬 **Nouvelle vidéo TikTok !**"
    await c.send(f"{r.mention if r else ''} {entete}\n{titre[:200]}\n{lien}".strip(),
                 allowed_mentions=discord.AllowedMentions(roles=True, everyone=False))
    return True

async def verifier_tiktok(g):
    pseudo = conf(g, "tiktok-pseudo")
    if not pseudo or not salon(g, "tiktok"): return
    etat = D["tiktok"].setdefault(str(g.id), {})
    url = f"https://www.tiktok.com/@{pseudo}"
    try:  # vidéos : les identifiants TikTok grandissent avec le temps
        info = await asyncio.to_thread(lire_tiktok, url, True)
        videos = sorted((v for v in info.get("entries") or [] if str(v.get("id", "")).isdigit()), key=lambda v: int(v["id"]))
        if videos:
            if "max" not in etat: etat["max"] = int(videos[-1]["id"]); save()  # 1er passage : on n'annonce rien
            for v in videos:
                if int(v["id"]) > etat["max"] and await pub_tiktok(g, False, f"{url}/video/{v['id']}", v.get("title") or ""):
                    etat["max"] = int(v["id"]); save()
    except Exception as e: print(f"TikTok (vidéos) : {e}")
    try:
        info = await asyncio.to_thread(lire_tiktok, f"{url}/live", False)
        if info and info.get("is_live") and etat.get("live") != info.get("id"):
            if await pub_tiktok(g, True, f"{url}/live", info.get("title") or ""): etat["live"] = info.get("id"); save()
    except Exception as e:
        if "not currently live" not in str(e): print(f"TikTok (live) : {e}")

@tasks.loop(minutes=5)
async def veille_tiktok():
    for g in bot.guilds:
        try: await verifier_tiktok(g)
        except Exception as e: print(f"TikTok : {e}")
@veille_tiktok.before_loop
async def attendre_tiktok(): await bot.wait_until_ready()

@bot.tree.command(name="config-tiktok", description="Pseudo TikTok à surveiller")
@admin
async def config_tiktok(i: discord.Interaction, pseudo: str):
    p = pseudo.strip().rstrip("/").split("/")[-1].lstrip("@")
    if not re.fullmatch(r"[\w.]{2,24}", p): return await rep(i, "❌ Pseudo invalide", prive=True)
    D["cfg"][f"{i.guild.id}-tiktok-pseudo"] = p; D["tiktok"].pop(str(i.guild.id), None); save()
    await rep(i, "🎵 TikTok suivi", f"@{p}\nPense à `/config-salon tiktok ID` (salon vocal).", True)

@bot.tree.command(name="tiktok-pub", description="Publier à la main une vidéo ou un live")
@admin
@ac.rename(genre="type")
@ac.choices(genre=[ac.Choice(name=x, value=x) for x in ("video", "live")])
async def tiktok_pub(i: discord.Interaction, genre: str, lien: str):
    if not re.match(r"https://([\w-]+\.)?tiktok\.com/", lien): return await rep(i, "❌ Lien TikTok invalide", prive=True)
    await i.response.defer(ephemeral=True)
    fait = await pub_tiktok(i.guild, genre == "live", lien)
    await i.followup.send("✅ Publié" if fait else "Configure d'abord `/config-salon tiktok ID`.", ephemeral=True)

# ---------------- ANTI-RAID ----------------
# Le bot garde une copie des rôles et salons. Il ne crée que ce qui a disparu, et ne supprime jamais rien.
verrous = defaultdict(asyncio.Lock); en_attente = {}

def lire_droits(c):
    res = {}
    for cible, o in c.overwrites.items():
        a, b = o.pair()
        est_role = isinstance(cible, discord.Role) or getattr(cible, "type", None) is discord.Role
        res[str(cible.id)] = [a.value, b.value, "role" if est_role else "membre"]
    return res

def capturer(g):
    if not conf(g, "protection") or verrous[g.id].locked(): return
    vieux = D["sauve"].get(str(g.id), {"roles": {}, "salons": {}})
    roles = {str(r.id): {"nom": r.name, "couleur": r.colour.value, "perms": r.permissions.value, "hoist": r.hoist,
                         "mention": r.mentionable, "pos": r.position, "membres": [m.id for m in r.members]}
             for r in g.roles if not r.is_default() and not r.managed}
    for k, v in vieux["roles"].items():  # un rôle disparu reste en mémoire pour être reconstruit
        if k not in roles and not g.get_role(int(k)): roles[k] = v
    salons = {}
    for c in g.channels:
        anc = vieux["salons"].get(str(c.id), {})
        d = {"type": c.type.name, "nom": c.name, "cat": c.category_id, "pos": c.position, "droits": lire_droits(c),
             "sujet": getattr(c, "topic", None), "lent": getattr(c, "slowmode_delay", 0), "nsfw": getattr(c, "nsfw", False),
             "debit": getattr(c, "bitrate", 64000), "places": getattr(c, "user_limit", 0)}
        if anc.get("cat") and not d["cat"] and not g.get_channel(anc["cat"]): d["cat"] = anc["cat"]
        for k, v in anc.get("droits", {}).items():
            if v[2] == "role" and k not in d["droits"] and not g.get_role(int(k)): d["droits"][k] = v
        salons[str(c.id)] = d
    for k, v in vieux["salons"].items():
        if k not in salons and not g.get_channel(int(k)): salons[k] = v
    D["sauve"][str(g.id)] = {"roles": roles, "salons": salons}; save()

def remplacer_id(g, ancien, neuf):
    """Après reconstruction, l'ID change : on met la configuration à jour toute seule."""
    for k, v in D["cfg"].items():
        if v == ancien: D["cfg"][k] = neuf
    for l in D["menu"].get(str(g.id), {}).values():
        l[:] = [neuf if x == ancien else x for x in l]
    for d in D["sauve"][str(g.id)]["salons"].values():
        if d["cat"] == ancien: d["cat"] = neuf
        if str(ancien) in d["droits"]: d["droits"][str(neuf)] = d["droits"].pop(str(ancien))

async def recreer_salon(g, d, categorie, droits):
    base = {"name": d["nom"], "overwrites": droits, "reason": "Anti-raid"}
    if d["type"] == "category": return await g.create_category(position=d["pos"], **base)
    base["category"] = categorie
    if d["type"] in ("text", "news"):
        return await g.create_text_channel(position=d["pos"], topic=d["sujet"] or "", slowmode_delay=d["lent"], nsfw=d["nsfw"], **base)
    if d["type"] == "voice":
        return await g.create_voice_channel(position=d["pos"], bitrate=int(min(d["debit"], g.bitrate_limit)), user_limit=d["places"], **base)
    if d["type"] == "stage_voice": return await g.create_stage_channel(position=d["pos"], **base)
    if d["type"] == "forum": return await g.create_forum(topic=d["sujet"] or "", **base)

async def restaurer(g):
    async with verrous[g.id]:
        s = D["sauve"].get(str(g.id))
        if not s or not conf(g, "protection"): return
        vivants, faits, echecs = {}, [], []
        def objet(x): return vivants.get(x) or g.get_role(x) or g.get_channel(x)
        def construire_droits(d):
            res = {}
            for k, (a, b, genre) in d["droits"].items():
                cible = objet(int(k)) if genre == "role" else g.get_member(int(k))
                if int(k) == g.id: cible = g.default_role
                if cible: res[cible] = discord.PermissionOverwrite.from_pair(discord.Permissions(a), discord.Permissions(b))
            return res
        # 1) les rôles (avant les salons, à cause des permissions)
        nouveaux_roles = []
        for k, d in sorted(s["roles"].items(), key=lambda x: x[1]["pos"]):
            if g.get_role(int(k)): continue
            try:
                r = await g.create_role(name=d["nom"], colour=discord.Colour(d["couleur"]), hoist=d["hoist"], mentionable=d["mention"],
                                        permissions=discord.Permissions(d["perms"] & g.me.guild_permissions.value), reason="Anti-raid")
            except discord.HTTPException as e: echecs.append(f"rôle {d['nom']} ({e.status})"); continue
            s["roles"][str(r.id)] = s["roles"].pop(k); remplacer_id(g, int(k), r.id); save()
            vivants[r.id] = r; nouveaux_roles.append((r, d)); faits.append(f"rôle {d['nom']}")
        # 2) les catégories, puis les salons
        ordre = sorted(s["salons"].items(), key=lambda x: (x[1]["type"] != "category", x[1]["pos"]))
        for k, d in ordre:
            if g.get_channel(int(k)): continue
            try: c = await recreer_salon(g, d, objet(d["cat"]) if d["cat"] else None, construire_droits(d))
            except discord.HTTPException as e: echecs.append(f"salon {d['nom']} ({e.status})"); continue
            if not c: continue
            s["salons"][str(c.id)] = s["salons"].pop(k); remplacer_id(g, int(k), c.id); save()
            vivants[c.id] = c; faits.append(f"salon {d['nom']}")
        # 3) on répare les salons restés en place (catégorie et permissions perdues)
        for k, d in list(s["salons"].items()):
            c = g.get_channel(int(k))
            if not c or c.id in vivants: continue
            try:
                if d["cat"] in vivants and c.category_id != d["cat"]: await c.edit(category=vivants[d["cat"]])
                for r, _ in nouveaux_roles:
                    if str(r.id) in d["droits"]:
                        a, b, _g = d["droits"][str(r.id)]
                        await c.set_permissions(r, overwrite=discord.PermissionOverwrite.from_pair(discord.Permissions(a), discord.Permissions(b)))
            except discord.HTTPException: echecs.append(f"réglages de {d['nom']}")
        # 4) on remet la hiérarchie et les rôles aux membres
        for r, d in nouveaux_roles:
            try: await r.edit(position=max(1, min(d["pos"], g.me.top_role.position - 1)))
            except discord.HTTPException: pass
        for r, d in nouveaux_roles:
            for uid in d["membres"]:
                m = g.get_member(uid)
                if m:
                    try: await m.add_roles(r, reason="Anti-raid")
                    except discord.HTTPException: pass
        if faits or echecs:
            texte = "Reconstruit : " + (", ".join(faits) or "rien") + (f"\nImpossible : {', '.join(echecs)}" if echecs else "")
            await log(g, "🚨 Anti-raid", texte)
            await mp(g.owner, f"🚨 Anti-raid sur {g.name}", texte)

def alerte(g):
    """Attend 5 s après la dernière suppression, puis reconstruit tout d'un coup."""
    if not conf(g, "protection"): return
    ancienne = en_attente.get(g.id)
    if ancienne and not ancienne.done(): ancienne.cancel()
    async def plus_tard():
        await asyncio.sleep(5)
        en_attente.pop(g.id, None)  # une nouvelle alerte n'interrompt plus ce travail
        await restaurer(g)
    en_attente[g.id] = asyncio.create_task(plus_tard())

@bot.listen()
async def on_guild_channel_delete(c): alerte(c.guild)
@bot.listen()
async def on_guild_role_delete(r): alerte(r.guild)
@bot.listen()
async def on_guild_channel_create(c): capturer(c.guild)
@bot.listen()
async def on_guild_channel_update(a, b): capturer(b.guild)
@bot.listen()
async def on_guild_role_create(r): capturer(r.guild)
@bot.listen()
async def on_guild_role_update(a, b): capturer(b.guild)

@tasks.loop(minutes=5)
async def veille_raid():  # rattrape aussi ce qui a été supprimé pendant que le bot était éteint
    for g in bot.guilds:
        try:
            await restaurer(g); capturer(g)
        except Exception as e: print(f"Anti-raid : {e!r}")
@veille_raid.before_loop
async def attendre_raid(): await bot.wait_until_ready()

@bot.tree.command(description="Activer ou désactiver la protection anti-raid")
@admin
@ac.choices(etat=[ac.Choice(name=x, value=x) for x in ("activer", "desactiver")])
async def protection(i: discord.Interaction, etat: str):
    if i.user.id != i.guild.owner_id: return await rep(i, "❌ Réservé au propriétaire", prive=True)
    actif = etat == "activer"
    D["cfg"][f"{i.guild.id}-protection"] = actif; D["sauve"].pop(str(i.guild.id), None); save()
    capturer(i.guild)
    await rep(i, "🛡️ Protection " + ("activée" if actif else "désactivée"),
              "Copie des rôles et salons enregistrée. Désactive-la avant de supprimer toi-même quelque chose." if actif
              else "Tu peux supprimer des salons ou rôles : le bot ne les reconstruira pas.", True)

bot.run(os.getenv("DISCORD_TOKEN") or input("Token du bot : ").strip())
