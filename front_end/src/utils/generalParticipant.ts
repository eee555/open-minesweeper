import { TournamentParticipant } from './tournaments';

export class GeneralParticipant extends TournamentParticipant {
    public row_data: Record<string, unknown>;

    public constructor(init: Partial<GeneralParticipant> = {}) {
        super(init);
        this.row_data = init.row_data ?? {};
    }
}
