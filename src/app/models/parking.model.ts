export interface ParkingLot {
  id: number;
  name: string;
  available: number;
  total: number;
  distance: string;
  lat: number;
  lng: number;
  category: string;
  zoneType: string;
  hourlyRate: number;
}

export interface ParkingSpot {
  id: string;
  type: string;
  available: boolean;
}
