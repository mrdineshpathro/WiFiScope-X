import { ArrowUpRight, CircleHelp, Laptop, Router, Smartphone, Wifi, WifiOff } from 'lucide-react';
import type { Device } from '../types';
import { formatDate } from './ui';

function DeviceGlyph({ type }: { type: string }) {
  if (type === 'wireless') return <Wifi size={17} />;
  if (type === 'ethernet') return <Laptop size={17} />;
  if (type === 'router') return <Router size={17} />;
  if (type === 'mobile') return <Smartphone size={17} />;
  return <CircleHelp size={17} />;
}

export function DeviceTable({ devices, onSelect }: { devices: Device[]; onSelect: (device: Device) => void }) {
  if (!devices.length) return <div className="table-empty">No passive neighbor or readable DHCP-lease entries are currently stored. This does not mean the network is empty.</div>;
  return (
    <div className="table-scroll"><table className="data-table"><thead><tr><th>DEVICE</th><th>ADDRESS</th><th>MAC ADDRESS</th><th>INTERFACE</th><th>OBSERVED</th><th>STATE</th><th /></tr></thead>
      <tbody>{devices.map((device) => {
        const title = device.alias || device.hostname || device.mac || device.id;
        const address = device.addresses.find((item) => item.family === 4)?.address || device.addresses[0]?.address || '—';
        return <tr key={device.id} onClick={() => onSelect(device)} className="clickable-row">
          <td><div className="device-name-cell"><span className={`device-glyph ${device.online ? 'device-glyph-online' : ''}`}><DeviceGlyph type={device.connection_type} /></span><span><b>{title}</b><small>{device.alias ? (device.hostname || device.id) : device.connection_type === 'unknown' ? 'Type unknown' : device.connection_type}</small></span></div></td>
          <td><span className="mono">{address}</span>{device.addresses.length > 1 && <small className="subcell">+{device.addresses.length - 1} address{device.addresses.length > 2 ? 'es' : ''}</small>}</td>
          <td className="mono muted-cell">{device.mac || 'Not available'}</td>
          <td>{device.interface || '—'}</td>
          <td>{formatDate(device.last_seen || device.first_seen)}</td>
          <td><span className={`state-badge ${device.online ? 'state-online' : 'state-quiet'}`}>{device.online ? <><span className="tiny-dot" />Online neighbor</> : <><WifiOff size={12} />Lease / unknown</>}</span></td>
          <td><button className="row-action" aria-label={`View ${title}`} onClick={(event) => { event.stopPropagation(); onSelect(device); }}><ArrowUpRight size={16} /></button></td>
        </tr>;
      })}</tbody>
    </table></div>
  );
}
