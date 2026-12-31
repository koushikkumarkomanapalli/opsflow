import { ROLES, TENANTS, tokenFor, type Health, type Identity, type Role, type Tenant } from '../api';

interface Props {
  identity: Identity;
  onChange: (identity: Identity) => void;
  health: Health | null;
}

export default function UserSwitcher({ identity, onChange, health }: Props) {
  return (
    <div className="user-switcher">
      <label>
        Tenant
        <select
          value={identity.tenant}
          onChange={(e) => onChange({ ...identity, tenant: e.target.value as Tenant })}
        >
          {TENANTS.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </label>
      <label>
        Role
        <select
          value={identity.role}
          onChange={(e) => onChange({ ...identity, role: e.target.value as Role })}
        >
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
      </label>
      <span className="token" title="Demo bearer token sent with every request">
        Bearer {tokenFor(identity)}
      </span>
      <span className={health ? 'health ok' : 'health down'}>
        {health ? `API ok · cache: ${health.cache_backend}` : 'API unreachable'}
      </span>
    </div>
  );
}
