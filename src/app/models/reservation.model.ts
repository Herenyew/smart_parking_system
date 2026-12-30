export interface Reservation {
  id: string;
  lotId: number;
  lotName: string;
  spotId: string;
  startTime: string;
  endTime: string;
  duration: number;
  vehicleType: string;
  total: number;
  status: string;
  paymentStatus: string;
}

export interface CreateReservationPayload {
  lotId: number;
  spotId: string;
  startTime: string;
  duration: number;
  vehicleType: string;
}

export interface ExtendReservationPayload {
  hours: 1;
}
