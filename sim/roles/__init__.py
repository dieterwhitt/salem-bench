# dieter whittngham
# 12/03/2026
from .ambusher import Ambusher
from .arsonist import Arsonist
from .blackmailer import Blackmailer
from .bodyguard import Bodyguard
from .bootlegger import Bootlegger
from .consigliere import Consigliere
from .disguiser import Disguiser
from .doctor import Doctor
from .executioner import Executioner
from .forger import Forger
from .framer import Framer
from .godfather import Godfather
from .hypnotist import Hypnotist
from .investigator import Investigator
from .jailor import Jailor
from .janitor import Janitor
from .jester import Jester
from .lookout import Lookout
from .mafioso import Mafioso
from .mayor import Mayor
from .medium import Medium
from .retributionist import Retributionist
from .serial_killer import SerialKiller
from .sheriff import Sheriff
from .spy import Spy
from .tavern_keeper import TavernKeeper
from .transporter import Transporter
from .veteran import Veteran
from .vigilante import Vigilante
from .werewolf import Werewolf
from .witch import Witch

RANKED_ROLES = (
    Jailor, Investigator, Lookout, Sheriff, Spy, Bodyguard, Doctor,
    Mayor, Medium, Retributionist, TavernKeeper, Transporter, Veteran, Vigilante,
    Godfather, Mafioso, Ambusher, Blackmailer, Bootlegger, Consigliere,
    Disguiser, Forger, Framer, Hypnotist, Janitor,
    Executioner, Jester, Witch, Arsonist, SerialKiller, Werewolf,
)
