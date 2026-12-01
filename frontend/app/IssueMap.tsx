"use client";

import {
  CircleMarker,
  MapContainer,
  Popup,
  TileLayer,
  useMapEvents,
} from "react-leaflet";

type MapIssue = {
  id: number;
  title: string;
  complaint_number: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
};

type IssueMapProps = {
  issues: MapIssue[];
  selected?: [number, number] | null;
  onSelect?: (latitude: number, longitude: number) => void;
};

function LocationPicker({
  onSelect,
}: {
  onSelect?: (latitude: number, longitude: number) => void;
}) {
  useMapEvents({
    click(event) {
      onSelect?.(event.latlng.lat, event.latlng.lng);
    },
  });
  return null;
}

export default function IssueMap({ issues, selected, onSelect }: IssueMapProps) {
  const firstLocated = issues.find((issue) => issue.latitude != null && issue.longitude != null);
  const center: [number, number] = selected
    ? selected
    : firstLocated
      ? [firstLocated.latitude!, firstLocated.longitude!]
      : [34.0837, 74.7973];

  return (
    <div className="overflow-hidden rounded-2xl border">
      <MapContainer
        key={`${center[0]}-${center[1]}`}
        center={center}
        zoom={selected ? 14 : 12}
        scrollWheelZoom
        className="h-[380px] w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <LocationPicker onSelect={onSelect} />
        {issues.map((issue) =>
          issue.latitude != null && issue.longitude != null ? (
            <CircleMarker
              key={issue.id}
              center={[issue.latitude, issue.longitude]}
              radius={8}
              pathOptions={{ color: "#047857", fillColor: "#10b981", fillOpacity: 0.9 }}
            >
              <Popup>
                <strong>{issue.title}</strong>
                <br />
                {issue.complaint_number} · {issue.status.replaceAll("_", " ")}
              </Popup>
            </CircleMarker>
          ) : null,
        )}
        {selected && (
          <CircleMarker
            center={selected}
            radius={9}
            pathOptions={{ color: "#b91c1c", fillColor: "#ef4444", fillOpacity: 0.9 }}
          >
            <Popup>Selected report location</Popup>
          </CircleMarker>
        )}
      </MapContainer>
    </div>
  );
}
