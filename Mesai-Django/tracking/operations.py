import hashlib
import logging
from .repository import locked_state, save_state
from . import domain as d

logger = logging.getLogger(__name__)

def report_issue(key, title, detail, recovered=False):
    try:
        with locked_state() as (site,state):
            issues=state.setdefault('systemIssues',{})
            old=issues.get(key)
            signature=hashlib.sha256((title+'\n'+detail).encode()).hexdigest()
            if recovered:
                if not old: return True
                issues.pop(key,None)
            else:
                if old and old.get('signature')==signature: return True
                issues[key]={'at':d.now_ms(),'signature':signature}
            d.notice(state,'management',title,detail)
            save_state(site,state,snapshot=False)
            return True
    except Exception:
        logger.exception('System notice could not be saved (%s)',key)
        return False
